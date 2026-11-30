"""Recipe card badges and explanations, error kinds from services, and config migration."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.config.store import ConfigStore
from receitas.domain.parsing import parse_email
from receitas.domain.review import ATTENTION, LOOK, QUEUED, READY, WORKING, card_state
from receitas.errors import describe
from receitas.services.http import ServiceError, request


def row(**changes):
    r = parse_email('https://youtu.be/abcdefghijk (Bolo)')[0][0]
    r.update(channel='Canal', ingredients='2 ovos', status='grounded', extraction_status='grounded')
    r.update(changes)
    return r


class CardStateTests(unittest.TestCase):
    def test_three_calm_states(self):
        self.assertEqual(card_state(row()).kind, READY)
        self.assertEqual(
            card_state(row(approved=True, file='/x.docx')).explanation,
            'Documento criado. Dê dois cliques para abrir.',
        )
        self.assertEqual(
            card_state(row(status='review', extraction_status='review', issues=['partial'])).kind, LOOK
        )
        self.assertEqual(card_state(row(source_kind='transcript')).kind, LOOK)
        self.assertEqual(card_state(row(ingredients='')).kind, ATTENTION)
        self.assertEqual(card_state(row(document_dirty=True)).kind, ATTENTION)

    def test_progress_states(self):
        self.assertEqual(card_state(row(status='pending')).kind, QUEUED)
        self.assertEqual(card_state(row(), working=True).kind, WORKING)
        self.assertEqual(card_state(row(status='pending')).label, 'Na fila')

    def test_errors_use_the_friendly_short_text(self):
        state = card_state(row(status='error', error_kind='youtube_key_invalid'))
        self.assertEqual(state.kind, ATTENTION)
        self.assertEqual(state.label, 'Precisa de você')
        self.assertEqual(state.explanation, describe('youtube_key_invalid').short)
        self.assertIn('Drive', card_state(row(status='upload_error')).explanation)


class ServiceKindTests(unittest.TestCase):
    def kind_for(self, url, status):
        response = SimpleNamespace(ok=False, status_code=status, headers={}, text='')
        with patch('receitas.services.http.requests.request', return_value=response):
            with self.assertRaises(ServiceError) as caught:
                request('GET', url)
        return caught.exception

    def test_youtube_and_groq_refusals_get_the_right_explanation(self):
        yt = 'https://www.googleapis.com/youtube/v3/videos'
        groq = 'https://api.groq.com/openai/v1/chat/completions'
        self.assertEqual(self.kind_for(yt, 400).kind, 'youtube_key_invalid')
        self.assertEqual(self.kind_for(yt, 403).kind, 'quota')
        self.assertEqual(self.kind_for(groq, 401).kind, 'groq_key_invalid')
        self.assertEqual(self.kind_for(groq, 404).kind, 'model_unavailable')
        err = self.kind_for(groq, 418)
        self.assertEqual(err.kind, 'unexpected')
        self.assertNotIn('418', str(err), 'codes stay in the technical details')
        self.assertIn('418', err.detail)


class ConfigMigrationTests(unittest.TestCase):
    def test_version_one_light_theme_now_follows_the_computer(self):
        with tempfile.TemporaryDirectory() as d:
            store = ConfigStore(Path(d))
            store.path.write_text(json.dumps({'version': 1, 'settings': {'theme': 'light'}, 'keys': {}}))
            self.assertEqual(store.load([])[0]['theme'], 'auto')
            store.path.write_text(json.dumps({'version': 1, 'settings': {'theme': 'dark'}, 'keys': {}}))
            self.assertEqual(store.load([])[0]['theme'], 'dark')
            store.path.write_text(json.dumps({'version': 2, 'settings': {'theme': 'light'}, 'keys': {}}))
            self.assertEqual(store.load([])[0]['theme'], 'light', 'a choice made in version 2 is kept')
