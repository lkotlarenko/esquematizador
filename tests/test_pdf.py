"""Saving a recipe as PDF: Word on Windows, LibreOffice elsewhere, plain errors otherwise."""

import base64
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.documents import pdf
from receitas.documents.pdf import libreoffice, pdf_path, save_pdf, word_script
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

    def test_word_script_is_quoted_and_closes_word(self):
        docx = Path("C:/Pasta D'Ávila/a.docx")
        script = word_script(docx, docx.with_suffix('.pdf'))
        quoted = str(docx).replace("'", "''")  # Windows writes the path with backslashes
        self.assertIn(f"'{quoted}', $false, $true", script)  # opened read-only
        self.assertIn('ExportAsFixedFormat', script)
        self.assertIn('$word.Quit()', script.split('finally')[1])

    def test_windows_uses_word(self):
        def fake_run(command, **_):
            script = base64.b64decode(command[-1]).decode('utf-16-le')
            self.assertIn('Word.Application', script)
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
