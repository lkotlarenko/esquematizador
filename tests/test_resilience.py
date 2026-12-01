"""Pause/cancel, partial recovery of damaged data and portable fonts."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.config.store import ConfigStore
from receitas.domain.extraction import validate_selection
from receitas.services import groq, http
from receitas.services.http import Cancelled, ServiceError
from receitas.services.listen import fallback
from receitas.storage.recovery import clean_rows, load_rows

RECIPE = {'id': 'abcdefghijk', 'name': 'Bolo', 'video_title': 'Bolo', 'description': '2 ovos'}


class CancelTests(unittest.TestCase):
    def test_cancelled_before_any_request(self):
        stop = threading.Event()
        stop.set()
        with patch.object(http.requests, 'request') as req:
            with self.assertRaises(Cancelled):
                http.request('GET', 'https://example.test/', cancel=stop)
        req.assert_not_called()

    def test_pause_interrupts_retry_backoff(self):
        stop = threading.Event()

        def busy(*args, **kwargs):
            stop.set()  # the user presses Pause while the server is struggling
            return SimpleNamespace(ok=False, status_code=503, headers={}, text='')

        with patch.object(http.requests, 'request', side_effect=busy) as req:
            with self.assertRaises(Cancelled):
                http.request('GET', 'https://example.test/', cancel=stop)
        self.assertEqual(req.call_count, 1)

    def test_cancelled_is_a_friendly_service_error(self):
        self.assertIsInstance(Cancelled(), ServiceError)
        self.assertIn('Pausada', str(Cancelled()))
        self.assertEqual(Cancelled().kind, 'cancelled')

    def test_extract_does_not_hide_pause_as_audit_failure(self):
        first = validate_selection(
            {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}, '2 ovos'
        )
        settings = dict(DEFAULTS, cleanup_pass=True)
        with (
            patch.object(groq, 'select', return_value=first),
            patch.object(groq, 'audit', side_effect=Cancelled),
        ):
            with self.assertRaises(Cancelled):
                groq.extract(dict(RECIPE), settings, 'k')

    def test_extract_passes_cancel_event_to_http(self):
        stop = threading.Event()
        reply = {
            'choices': [
                {
                    'finish_reason': 'stop',
                    'message': {
                        'content': json.dumps(
                            {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}], 'reason': ''}
                        )
                    },
                }
            ]
        }
        with patch.object(groq, 'request', return_value=reply) as req:
            groq.select(dict(RECIPE), dict(DEFAULTS, _cancel=stop), 'k')
        self.assertIs(req.call_args.kwargs['cancel'], stop)

    def test_transcript_fallback_propagates_pause(self):
        empty = {'ingredients': '', 'evidence': [], 'status': 'review', 'note': '', 'issues': []}
        with (
            patch('receitas.services.transcript.fetch_transcript', return_value='dois ovos'),
            patch('receitas.services.groq.spoken_select', side_effect=Cancelled()),
        ):
            with self.assertRaises(Cancelled):
                fallback(dict(RECIPE), empty, dict(DEFAULTS, listen_videos=False), 'k')


class PartialRecoveryTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def test_one_bad_row_does_not_hide_the_day(self):
        good = {'id': 'abcdefghijk', 'status': 'review', 'name': 'Bolo'}
        bad_type = {'id': 'ABCDEFGHIJK', 'status': 'review', 'evidence': 'oops'}
        bad_status = {'id': 'Abc123xyz_0', 'status': 'unknown'}
        rejected = []
        rows = clean_rows([good, bad_type, 'garbage', bad_status, dict(good)], rejected)
        self.assertEqual([r['id'] for r in rows], ['abcdefghijk'])
        self.assertEqual(len(rejected), 4)  # two invalid, one non-dict, one duplicate
        with self.assertRaises(ValueError):
            clean_rows([good, bad_type])  # strict mode for callers that need it

    def test_damaged_first_copy_does_not_block_valid_duplicate(self):
        rows = clean_rows(
            [{'id': 'abcdefghijk', 'status': 'nope'}, {'id': 'abcdefghijk', 'status': 'review'}], []
        )
        self.assertEqual(len(rows), 1)

    def test_load_rows_keeps_good_entries_and_saves_the_rest(self):
        day = self.root / '2026-11-25.json'
        day.write_text(
            json.dumps([{'id': 'abcdefghijk', 'status': 'saved'}, {'id': 'bad'}]), encoding='utf-8'
        )
        notices = []
        rows = load_rows(day, notices)
        self.assertEqual(len(rows), 1)
        self.assertTrue(day.exists(), 'the day file itself is not quarantined')
        self.assertEqual(len(notices), 1)
        self.assertIn('1 receita danificada', notices[0])
        saved = list(self.root.glob('2026-11-25.ignoradas-*.json'))
        self.assertEqual(json.loads(saved[0].read_text()), [{'id': 'bad'}])

    def test_unreadable_day_still_quarantined_whole(self):
        day = self.root / '2026-11-25.json'
        day.write_text('{broken', encoding='utf-8')
        notices = []
        self.assertEqual(load_rows(day, notices), [])
        self.assertTrue(list(self.root.glob('*.danificado-*')))

    def test_quarantine_falls_back_to_copy_when_rename_fails(self):
        day = self.root / 'day.json'
        day.write_text('{broken', encoding='utf-8')
        with patch.object(Path, 'rename', side_effect=PermissionError):
            self.assertEqual(load_rows(day, []), [])
        self.assertEqual(next(self.root.glob('*.danificado-*')).read_text(), '{broken')

    def test_bad_setting_resets_alone_with_notice(self):
        store = ConfigStore(self.root)
        store.path.write_text(
            json.dumps(
                {
                    'version': 1,
                    'settings': {'author': 'Pessoa', 'workers': 'três', 'theme': 'neon'},
                    'keys': {},
                }
            ),
            encoding='utf-8',
        )
        notices = []
        settings, _, _ = store.load(notices)
        self.assertEqual(settings['author'], 'Pessoa')
        self.assertEqual(settings['workers'], DEFAULTS['workers'])
        self.assertEqual(settings['theme'], DEFAULTS['theme'])
        self.assertEqual(len(notices), 1)
        self.assertIn('tema', notices[0])
        self.assertFalse(list(self.root.glob('*.danificado-*')), 'a fixable file is not quarantined')


class FontTests(unittest.TestCase):
    def setUp(self):
        try:
            from receitas.ui.theme import palette as theme
        except ImportError:
            self.skipTest('Tk is not installed')
        self.theme = theme

    def test_prefers_installed_platform_font(self):
        with patch.object(self.theme.tkfont, 'families', return_value=('DejaVu Sans', 'Noto Sans')):
            self.assertEqual(self.theme.pick_font_family(None, 'linux'), 'Noto Sans')
        with patch.object(self.theme.tkfont, 'families', return_value=('Arial', 'Segoe UI')):
            self.assertEqual(self.theme.pick_font_family(None, 'win32'), 'Segoe UI')

    def test_falls_back_to_tk_default(self):
        default = SimpleNamespace(actual=lambda key: 'Fallback Sans')
        with (
            patch.object(self.theme.tkfont, 'families', return_value=('Comic Neue',)),
            patch.object(self.theme.tkfont, 'nametofont', return_value=default),
        ):
            self.assertEqual(self.theme.pick_font_family(None, 'darwin'), 'Fallback Sans')


class FastSaves(unittest.TestCase):
    def test_big_files_are_compact_small_files_readable(self):
        from receitas.storage.files import READABLE_LIMIT, atomic_json, json_text

        small = {'a': 1, 'nome': 'açúcar'}
        self.assertIn('\n  ', json_text(small))
        big = [{'description': 'x' * 1000, 'n': i} for i in range(40)]
        text = json_text(big)
        self.assertGreater(len(text), READABLE_LIMIT)
        self.assertNotIn('\n', text)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'dia.json'
            atomic_json(path, big)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), big)
            self.assertEqual([p.name for p in Path(d).iterdir()], ['dia.json'])
