import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document

from receitas.config.defaults import DEFAULTS
from receitas.config.schema import clean_settings
from receitas.documents.templates import default_template
from receitas.documents.writer import save_document
from receitas.domain.audit import reconcile, shuffle_result
from receitas.domain.extraction import validate_selection
from receitas.domain.parsing import parse_email
from receitas.services.drive import sync_local
from receitas.services.http import ServiceError, _retry_seconds, request
from receitas.services.youtube import youtube
from receitas.storage.files import atomic_text, publish_file, safe_filename
from receitas.storage.recovery import AlreadyRunning, InstanceLock, clean_rows, diagnostic, load_recoverable


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_corrupt_json_quarantine(self):
        p = self.root / 'settings.json'
        p.write_text('{broken')
        notices = []
        self.assertEqual(load_recoverable(p, {}, clean_settings, notices), {})
        self.assertFalse(p.exists())
        self.assertEqual(next(self.root.glob('*.danificado-*')).read_text(), '{broken')
        self.assertTrue(notices)

    def test_wrong_root_type_quarantine(self):
        p = self.root / 'day.json'
        p.write_text('{}')
        notices = []
        self.assertEqual(load_recoverable(p, [], clean_rows, notices), [])
        self.assertTrue(notices)

    def test_settings_type_and_bounds(self):
        self.assertEqual(clean_settings({'font_size': 100, 'workers': 0})['workers'], 1)
        # One bad value resets only itself; the rest of the settings survive.
        problems = []
        s = clean_settings(
            {'auto_generate': 'false', 'theme': 'neon', 'output': ' ', 'author': 'Pessoa'}, problems=problems
        )
        self.assertFalse(s['auto_generate'])
        self.assertEqual(s['theme'], DEFAULTS['theme'])
        self.assertTrue(s['output'].strip())
        self.assertEqual(s['author'], 'Pessoa')
        self.assertEqual(sorted(problems), ['auto_generate', 'output', 'theme'])

    def test_legacy_row_and_duplicate(self):
        r = clean_rows([{'id': 'abcdefghijk', 'status': 'saved'}])[0]
        self.assertEqual(r['extraction_status'], 'review')
        self.assertEqual(r['file'], '')
        with self.assertRaises(ValueError):
            clean_rows([r, r])

    def test_bad_evidence(self):
        with self.assertRaises(ValueError):
            clean_rows([{'id': 'abcdefghijk', 'evidence': [{'line': True, 'quote': 'ovo'}]}])

    def test_atomic_text_failure_preserves_previous(self):
        p = self.root / 'keys.env'
        p.write_text('old')
        with patch('receitas.storage.files.os.replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                atomic_text(p, 'new')
        self.assertEqual(p.read_text(), 'old')
        self.assertEqual(list(self.root.glob('.tmp-*')), [])

    def test_exclusive_file_publication(self):
        a = self.root / 'temp'
        b = self.root / 'dest'
        a.write_bytes(b'new')
        b.write_bytes(b'old')
        with self.assertRaises(FileExistsError):
            publish_file(a, b)
        self.assertEqual(b.read_bytes(), b'old')

    def test_sync_failure_no_partial_file(self):
        src = self.root / 'a.docx'
        src.write_bytes(b'123')
        dest = self.root / 'drive'
        dest.mkdir()
        with patch('receitas.services.drive.shutil.copyfileobj', side_effect=OSError):
            with self.assertRaises(OSError):
                sync_local(src, dest, '2026-11-25')
        self.assertEqual(list(dest.rglob('*.docx')), [])
        self.assertEqual(list(dest.rglob('*.tmp')), [])

    def test_diagnostic_does_not_include_secrets(self):
        try:
            raise ValueError('key=SECRET')
        except ValueError as exc:
            diagnostic(self.root, exc, 'test')
        log = (self.root / 'runtime.log').read_text()
        self.assertIn('ValueError', log)
        self.assertNotIn('SECRET', log)

    def test_instance_lock_released(self):
        p = self.root / 'lock'
        with InstanceLock(p):
            with self.assertRaises(AlreadyRunning):
                with InstanceLock(p):
                    pass
        with InstanceLock(p):
            pass

    def test_html_link_and_reserved_filename(self):
        r, _ = parse_email('https://www.youtube.com/watch?foo=bar&amp;v=abcdefghijk (Bolo)')
        self.assertEqual(r[0]['id'], 'abcdefghijk')
        self.assertEqual(safe_filename('COM¹'), '_COM¹')

    def test_malformed_metadata(self):
        with patch(
            'receitas.services.youtube.request',
            return_value={'items': [None, {'id': 'abcdefghijk', 'snippet': {'description': None}}]},
        ):
            self.assertEqual(youtube(['abcdefghijk'], 'key'), {})
        with patch('receitas.services.youtube.request', return_value=[]):
            with self.assertRaises(ServiceError):
                youtube(['abcdefghijk'], 'key')

    def test_error_specific_and_no_key_leak(self):
        with patch(
            'requests.request',
            return_value=SimpleNamespace(ok=False, status_code=401, headers={}, text='secret'),
        ):
            with self.assertRaises(ServiceError) as caught:
                request('POST', 'https://api.groq.com/test')
            self.assertEqual(caught.exception.kind, 'groq_key_invalid')
            self.assertNotIn('secret', str(caught.exception) + caught.exception.detail)

    def test_nonfinite_retry_header(self):
        for x in ['NaN', 'inf', '-inf']:
            self.assertEqual(_retry_seconds(x, 3), 3)

    def test_contradictory_audit_preserves(self):
        src = '2 ovos\n1 limão'
        raw = {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}
        primary = validate_selection(raw, src)
        result = reconcile(primary, {'status': 'ausente', 'items': [{'line': 2, 'quote': '1 limão'}]}, src)
        self.assertEqual(result['ingredients'], '2 ovos')
        self.assertEqual(result['status'], 'review')

    def test_single_component_flag(self):
        self.assertEqual(
            shuffle_result({'ingredients': '2 ovos', 'status': 'grounded'}, description='Massa:\n2 ovos')[
                'status'
            ],
            'review',
        )

    def test_characters_word_cannot_hold_are_left_out_not_refused(self):
        # 3.18.1: an old saved list with a control byte still becomes a clean document.
        r = parse_email('https://youtu.be/abcdefghijk (Bolo)')[0][0]
        r.update(channel='Canal', ingredients='2\x00 ovos', approved=True)
        path = save_document(r, default_template(), '2026-11-25', self.root)
        self.assertIn('2 ovos', [p.text for p in Document(path).paragraphs])
