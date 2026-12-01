"""Regression tests for the 3.9 stability fixes (S1–S9 in the audit)."""

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.documents.templates import default_template
from receitas.documents.updater import snapshot, update_ingredient_section
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.domain.review import needs_warning
from receitas.errors import AppError, describe
from receitas.services import components as comp
from receitas.storage import files
from receitas.system import desktop

ROOT = Path(__file__).resolve().parent.parent


class S1DpiAwareness(unittest.TestCase):
    def test_outside_windows_nothing_happens(self):
        self.assertIsNone(desktop.enable_dpi_awareness(platform='linux'))
        self.assertIsNone(desktop.enable_dpi_awareness(platform='darwin'))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_windows_process_becomes_dpi_aware(self):
        # A fresh process: awareness can only be set once, before any window exists.
        code = 'from receitas.system.desktop import enable_dpi_awareness as e; print(e())'
        out = subprocess.run(
            [sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True, check=True
        )
        self.assertGreaterEqual(int(out.stdout.strip()), desktop.DPI_SYSTEM_AWARE)

    def test_the_installer_manifest_declares_it(self):
        manifest = (ROOT / 'installer' / 'windows' / 'esquematizador.manifest').read_text(encoding='utf-8')
        self.assertIn(
            '<dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware>',
            manifest,
        )
        self.assertIn('>system</dpiAwareness>', manifest)
        self.assertIn('Microsoft.Windows.Common-Controls', manifest)  # keep native-looking controls
        spec = (ROOT / 'installer' / 'esquematizador.spec').read_text(encoding='utf-8')
        self.assertIn("'esquematizador.manifest'", spec)

    def test_launcher_sets_it_before_the_first_window(self):
        try:
            from receitas.ui import launcher
        except ImportError:
            self.skipTest('Tk is not installed')
        with (
            patch.object(launcher, 'enable_dpi_awareness') as dpi,
            patch.object(launcher, 'InstanceLock', side_effect=RuntimeError('stop before any window')),
        ):
            with self.assertRaises(RuntimeError):
                launcher.main()
        dpi.assert_called_once()


class S2DocumentOpenInWord(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.row = parse_email('https://youtu.be/abcdefghijk (Bolo)')[0][0]
        self.row.update(
            channel='Canal', ingredients='2 ovos\n1 limão', status='review', extraction_status='review'
        )
        self.row['file'] = save_document(
            self.row, default_template(), '2026-11-25', self.root, automatic=True
        )
        self.row['export_warning'] = needs_warning(self.row)
        self.row.update(snapshot(self.row))
        self.path = Path(self.row['file'])
        self.row['ingredients'] = '3 ovos\n1 limão'

    def test_word_lock_file_gives_the_calm_explanation(self):
        (self.path.parent / ('~$' + self.path.name)).write_bytes(b'lock')
        before = self.path.read_bytes()
        with self.assertRaises(AppError) as caught:
            update_ingredient_section(self.path, self.row, self.root / 'backup')
        self.assertEqual(caught.exception.kind, 'document_open')
        self.assertEqual(self.path.read_bytes(), before)

    def test_windows_refusing_the_replacement_gives_the_same_explanation(self):
        before = self.path.read_bytes()
        with patch('receitas.documents.updater.os.replace', side_effect=PermissionError):
            with self.assertRaises(AppError) as caught:
                update_ingredient_section(self.path, self.row, self.root / 'backup')
        self.assertEqual(caught.exception.kind, 'document_open')
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse([p for p in self.path.parent.iterdir() if p.name.startswith('.receitas-')])

    def test_the_explanation_has_three_calm_parts(self):
        text = describe('document_open')
        self.assertTrue(text.what and text.why and text.steps and text.short)
        self.assertIn('Feche', ' '.join(text.steps))


class S3BriefWindowsLocks(unittest.TestCase):
    def test_a_short_lock_is_waited_out(self):
        calls, waits = [], []
        real = os.replace

        def flaky(src, dst):
            calls.append(dst)
            if len(calls) < 3:
                raise PermissionError('in use')
            real(src, dst)

        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'config.json'
            with patch('receitas.storage.files.os.replace', side_effect=flaky):
                with patch('receitas.storage.files.time.sleep', side_effect=waits.append):
                    files.atomic_json(target, {'ok': True})
            self.assertEqual(target.read_text(encoding='utf-8').count('ok'), 1)
            self.assertEqual(len(calls), 3)
            self.assertEqual(waits, [files.REPLACE_WAIT, files.REPLACE_WAIT * 2])
            self.assertEqual([p.name for p in Path(d).iterdir()], ['config.json'])  # no temp left

    def test_a_lasting_lock_still_reports_the_problem(self):
        with tempfile.TemporaryDirectory() as d:
            with (
                patch('receitas.storage.files.os.replace', side_effect=PermissionError('in use')),
                patch('receitas.storage.files.time.sleep'),
            ):
                with self.assertRaises(PermissionError):
                    files.atomic_text(Path(d) / 'x.txt', 'texto')
            self.assertEqual(list(Path(d).iterdir()), [])


class S4OneDownloadAtATime(unittest.TestCase):
    def test_quiet_refresh_steps_aside_while_a_repair_runs(self):
        with tempfile.TemporaryDirectory() as d:
            pieces = comp.Components(d, system='linux', arch='x64', check=lambda p: True)
            pieces.folder.mkdir(parents=True)
            pieces.ytdlp.write_bytes(b'x')
            pieces.deno.write_bytes(b'x')
            holding, release = threading.Event(), threading.Event()

            def repair():
                with comp.PIECES_LOCK:
                    holding.set()
                    release.wait(5)

            worker = threading.Thread(target=repair)
            worker.start()
            holding.wait(5)
            with patch.object(comp.Components, '_release') as network:
                self.assertFalse(pieces.update())  # didn't wait, didn't touch anything
            network.assert_not_called()
            release.set()
            worker.join(5)

    def test_install_and_repair_can_nest(self):
        self.assertIsInstance(comp.PIECES_LOCK, type(threading.RLock()))


class S5DroppedConnection(unittest.TestCase):
    def test_download_is_tried_once_more(self):
        attempts = []

        class Response:
            ok, status_code, headers = True, 200, {'content-length': '4'}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def iter_content(self, size):
                yield b'data'

        def get(url, **kwargs):
            attempts.append(url)
            if len(attempts) == 1:
                raise comp.requests.ConnectionError('wifi dropped')
            return Response()

        with tempfile.TemporaryDirectory() as d:
            pieces = comp.Components(d, system='linux')
            pieces.folder.mkdir(parents=True)
            with patch.object(comp.requests, 'get', side_effect=get):
                part = pieces._download('https://x/f', pieces.folder / 'f', sleep=lambda s: None)
            self.assertEqual(part.read_bytes(), b'data')
            self.assertEqual(len(attempts), 2)

    def test_still_offline_after_the_second_try(self):
        with tempfile.TemporaryDirectory() as d:
            pieces = comp.Components(d, system='linux')
            pieces.folder.mkdir(parents=True)
            with patch.object(comp.requests, 'get', side_effect=comp.requests.ConnectionError):
                with self.assertRaises(AppError) as caught:
                    pieces._download('https://x/f', pieces.folder / 'f', sleep=lambda s: None)
            self.assertEqual(caught.exception.kind, 'components_offline')


if __name__ == '__main__':
    unittest.main()
