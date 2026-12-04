"""Saving a recipe as PDF: Word on Windows, LibreOffice elsewhere, plain errors otherwise."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.documents import pdf
from receitas.documents.pdf import (
    WORD_SCRIPT,
    libreoffice,
    pdf_path,
    save_pdf,
    word_command,
    word_environment,
)
from receitas.documents.writer import save_document
from receitas.errors import AppError


def document(folder):
    row = {
        'id': 'abcdefghijk',
        'name': 'Bolo de fubá',
        'channel': 'C',
        'ingredients': '2 ovos',
        'approved': True,
    }
    return Path(save_document(row, None, '2026-11-25', folder))


class Unit(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.docx = document(self.root)

    def test_name_next_to_the_document_never_overwrites(self):
        first = pdf_path(self.docx)
        self.assertEqual(first, self.docx.with_suffix('.pdf'))
        first.write_bytes(b'%PDF')
        self.assertEqual(pdf_path(self.docx).name, 'Bolo de fubá (2).pdf')

    def test_word_is_asked_plainly_and_always_closed(self):
        # A fixed, readable script: no encoded command, no hidden-window switch (antivirus programs
        # treat those as warning signs), and the file names travel in environment variables.
        command = word_command(Path('powershell.exe'))
        self.assertEqual(command[:4], ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command'])
        self.assertNotIn('-EncodedCommand', command)
        self.assertNotIn('-WindowStyle', command)
        self.assertIn('Open($env:ESQ_WORD_DOCX, $false, $true)', WORD_SCRIPT)  # opened read-only
        self.assertIn('ExportAsFixedFormat($env:ESQ_WORD_PDF, 17)', WORD_SCRIPT)
        self.assertIn('$word.Quit()', WORD_SCRIPT.split('finally')[1])
        docx = Path("C:/Pasta D'Ávila/a.docx")
        env = word_environment(docx, docx.with_suffix('.pdf'))
        self.assertEqual(env['ESQ_WORD_DOCX'], str(docx))  # accents and apostrophes untouched
        self.assertTrue(env['ESQ_WORD_PDF'].endswith('a.pdf'))

    def test_windows_uses_word(self):
        def fake_run(command, env=None, **_):
            self.assertIn('Word.Application', command[-1])
            self.assertEqual(env['ESQ_WORD_DOCX'], str(self.docx))
            pdf_path(self.docx).write_bytes(b'%PDF-1.7')
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

        with patch.object(pdf, 'powershell', return_value=Path('powershell.exe')):
            made = save_pdf(self.docx, run=fake_run)
        self.assertEqual(made.read_bytes(), b'%PDF-1.7')

    def test_windows_without_word_or_libreoffice(self):
        missing = SimpleNamespace(returncode=1, stdout=b'', stderr=b'... 80040154 ...')
        with (
            patch.object(pdf, 'powershell', return_value=Path('powershell.exe')),
            patch.object(pdf, 'libreoffice', return_value=None),
        ):
            with self.assertRaises(AppError) as caught:
                save_pdf(self.docx, run=lambda *a, **k: missing)
        self.assertEqual(caught.exception.kind, 'pdf_unavailable')

    def test_word_failure_falls_back_to_libreoffice(self):
        calls = []

        def fake_run(command, **_):
            calls.append(command[0])
            if '--convert-to' in command:
                out = Path(command[command.index('--outdir') + 1])
                (out / (self.docx.stem + '.pdf')).write_bytes(b'%PDF')
            return SimpleNamespace(returncode=1, stdout=b'', stderr=b'')

        with (
            patch.object(pdf, 'powershell', return_value=Path('powershell.exe')),
            patch.object(pdf, 'libreoffice', return_value=Path('soffice')),
        ):
            self.assertTrue(save_pdf(self.docx, run=fake_run).is_file())
        self.assertEqual(calls, ['powershell.exe', 'soffice'])

    def test_nothing_available_elsewhere(self):
        with (
            patch.object(pdf, 'powershell', return_value=None),
            patch.object(pdf, 'libreoffice', return_value=None),
        ):
            with self.assertRaises(AppError) as caught:
                save_pdf(self.docx)
        self.assertEqual(caught.exception.kind, 'pdf_unavailable')

    def test_timeout_and_missing_document(self):
        def slow(*a, **k):
            raise subprocess.TimeoutExpired('soffice', 1)

        with (
            patch.object(pdf, 'powershell', return_value=None),
            patch.object(pdf, 'libreoffice', return_value=Path('soffice')),
        ):
            with self.assertRaises(AppError) as caught:
                save_pdf(self.docx, run=slow)
        self.assertEqual(caught.exception.kind, 'pdf_failed')
        with self.assertRaises(AppError) as caught:
            save_pdf(self.root / 'nao-existe.docx')
        self.assertEqual(caught.exception.kind, 'file_missing')


def gone(pid, wait=5.0):
    end = time.monotonic() + wait
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        try:  # a finished program waits as a 'zombie' until it is collected
            if Path(f'/proc/{pid}/stat').read_text().split()[2] == 'Z':
                return True
        except (OSError, IndexError):
            pass
        time.sleep(0.05)
    return False


class LibreOfficeTests(unittest.TestCase):
    def test_libreoffice_gets_its_own_settings_folder(self):
        seen = []

        def fake_run(command, **_):
            seen.append(command)
            out = Path(command[command.index('--outdir') + 1])
            (out / 'Bolo.pdf').write_bytes(b'%PDF')
            return subprocess.CompletedProcess(command, 0, b'', b'')

        with tempfile.TemporaryDirectory() as d:
            docx = Path(d) / 'Bolo.docx'
            docx.write_bytes(b'x')
            with (
                patch.object(pdf, 'powershell', return_value=None),
                patch.object(pdf, 'libreoffice', return_value=Path('soffice')),
            ):
                self.assertTrue(save_pdf(docx, run=fake_run).is_file())
        flag = next(a for a in seen[0] if a.startswith('-env:UserInstallation='))
        self.assertTrue(flag.split('=', 1)[1].startswith('file:'))

    @unittest.skipIf(os.name == 'nt', 'POSIX process groups')
    def test_a_stuck_program_is_closed_with_what_it_started(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'filho.pid'
            command = ['sh', '-c', f'sleep 30 & echo $! > {marker}; wait']
            started = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):
                pdf.run_tree(command, timeout=1)
            self.assertLess(time.monotonic() - started, 10)
            child = int(marker.read_text())
            self.assertTrue(gone(child), 'the program it started is gone too')

    def test_run_tree_returns_like_subprocess_run(self):
        done = pdf.run_tree([sys.executable, '-c', 'print("ok")'], timeout=30)
        self.assertEqual(done.returncode, 0)
        self.assertIn(b'ok', done.stdout)


@unittest.skipUnless(libreoffice() or os.name == 'nt', 'needs LibreOffice, or Windows')
class ForReal(unittest.TestCase):
    """With LibreOffice a real PDF is made; on Windows without Word the message must say so."""

    def test_real_conversion_or_clear_message(self):
        with tempfile.TemporaryDirectory() as d:
            docx = document(Path(d) / "Pasta João D'Ávila")
            try:
                made = save_pdf(docx)
            except AppError as exc:
                self.assertEqual(exc.kind, 'pdf_unavailable', exc.detail)  # e.g. CI Windows has no Word
                return
            self.assertTrue(made.read_bytes().startswith(b'%PDF'))


if __name__ == '__main__':
    unittest.main()
