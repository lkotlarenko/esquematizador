"""The per-recipe pipeline, tested without any window (services/pipeline.py)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.domain.parsing import parse_email
from receitas.services import listen, pipeline
from receitas.services.http import Cancelled, ServiceError
from receitas.services.transcript import TranscriptUnavailable

SNIPPET = {'title': 'Bolo de Cenoura', 'channelTitle': 'Canal', 'description': '2 ovos\n1 xícara de açúcar'}


def found(row, settings, key):
    return {
        'ingredients': '2 ovos\n1 xícara de açúcar',
        'evidence': [
            {'line': 1, 'quote': '2 ovos', 'pos': 0},
            {'line': 2, 'quote': '1 xícara de açúcar', 'pos': 0},
        ],
        'status': 'grounded',
        'note': 'Lista localizada.',
    }


class Pipeline(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.row = parse_email('https://youtu.be/abcdefghijk')[0][0]
        self.steps, self.notices, self.reports = [], [], []

    def ctx(self, **settings):
        return pipeline.ReadContext(
            settings=dict(DEFAULTS, cleanup_pass=False, **settings),
            groq_key='k',
            home=self.home,
            step=lambda vid, text: self.steps.append((vid, text)),
            notice=self.notices.append,
            report=lambda exc, where: self.reports.append(where),
        )

    def read(self, extract=found, ctx=None, snippet=SNIPPET):
        with (
            patch.object(pipeline, 'extract', side_effect=extract),
            patch.object(pipeline, 'finish_list', side_effect=lambda r, s, src: r),
        ):
            return pipeline.read_recipe(self.row, snippet, ctx or self.ctx())

    def test_written_list(self):
        row = self.read()
        self.assertEqual(row['status'], 'grounded')
        self.assertEqual(row['name'], 'Bolo de Cenoura')  # taken from the video when empty
        self.assertEqual(row['channel'], 'Canal')
        self.assertEqual(row['extraction_status'], 'grounded')
        self.assertEqual(row['metrics']['source'], 'description')
        self.assertFalse(row['approved'] or row['file'])

    def test_unavailable_video_is_a_plain_error(self):
        row = self.read(snippet=None)
        self.assertEqual((row['status'], row['error_kind']), ('error', 'video_unavailable'))
        self.assertFalse(row['approved'])

    def test_pause_puts_the_recipe_back_exactly(self):
        before = dict(self.row)

        def paused(*a):
            raise Cancelled()

        row = self.read(extract=paused)
        self.assertEqual(row, before)

    def test_a_previous_list_is_kept_when_the_new_reading_fails(self):
        self.row.update(ingredients='3 ovos', status='review')

        def fails(*a):
            raise ServiceError('busy')

        row = self.read(extract=fails)
        self.assertEqual(row['ingredients'], '3 ovos')
        self.assertTrue(row['note'].endswith('A lista anterior foi mantida.'))

    def test_empty_rereading_keeps_the_previous_list(self):
        self.row.update(ingredients='3 ovos', status='review')
        no_captions = TranscriptUnavailable('Este vídeo não tem legenda em português.')
        with patch.object(listen, 'caption_lines', side_effect=no_captions):
            row = self.read(
                extract=lambda *a: {'ingredients': '', 'evidence': [], 'status': 'review', 'note': ''}
            )
        self.assertEqual(row['ingredients'], '3 ovos')
        self.assertEqual(row['error_kind'], 'bad_response')

    def test_rereading_a_recipe_with_a_document_is_only_a_proposed_change(self):
        self.row.update(
            ingredients='3 ovos', status='saved', file=str(self.home / 'Bolo.docx'), approved=True
        )
        row = self.read()
        self.assertTrue(row['document_dirty'])
        self.assertEqual(row['status'], 'saved')
        self.assertEqual(row['file'], str(self.home / 'Bolo.docx'))
        self.assertIn('Atualizar documento', row['note'])

    def test_unexpected_problem_is_logged_and_explained(self):
        def boom(*a):
            raise KeyError('surprise')

        row = self.read(extract=boom)
        self.assertEqual(row['error_kind'], 'unexpected')
        self.assertEqual(self.reports, ['extração'])

    def test_no_list_marks_the_recipe_for_the_audio_question(self):
        ctx = self.ctx(transcript_fallback=False)
        ctx.ask_later = True
        row = self.read(
            extract=lambda *a: {'ingredients': '', 'evidence': [], 'status': 'review', 'note': ''}, ctx=ctx
        )
        self.assertTrue(row['audio_offer'])

    def test_a_pause_from_the_service_is_shown_and_the_recipe_still_finishes(self):
        from receitas.services import http

        def slow_then_found(*args):
            http._notify_wait(30)  # what request() does while it waits out a "slow down"
            return found(*args)

        row = self.read(extract=slow_then_found)
        self.assertIn((row['id'], pipeline.WAITING), self.steps)
        self.assertEqual(row['status'], 'grounded')

    def test_search_settings_listen_only_after_consent(self):
        settings, ask = pipeline.search_settings(dict(DEFAULTS))
        self.assertTrue(ask)
        self.assertFalse(settings['listen_videos'])
        settings, ask = pipeline.search_settings(
            dict(DEFAULTS, audio_consent_asked=True, auto_transcribe_audio=True)
        )
        self.assertFalse(ask)
        self.assertTrue(settings['listen_videos'])


if __name__ == '__main__':
    unittest.main()
