"""Imprimir with a choice of printer and copies: Word's own print window on Windows, the system's
printing (a PDF made in a temporary folder) on macOS and Linux."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.errors import AppError
from receitas.system import printing


def done(code=0, out=b'', err=b''):
    return SimpleNamespace(returncode=code, stdout=out, stderr=err)


class WordTests(unittest.TestCase):
    def test_word_shows_its_own_print_window_and_waits_for_the_pages(self):
        script = printing.WORD_PRINT_SCRIPT
        self.assertIn('Dialogs.Item(88).Show()', script)  # printer, copies, pages
        self.assertIn('BackgroundPrintingStatus', script)  # closing early would cancel the pages
        self.assertIn('$env:ESQ_PRINT_DOCX', script)
        self.assertIn('$word.Quit()', script)
        self.assertNotIn('ActivePrinter', script)  # never changes her default printer

    def test_results(self):
        seen = []

        def run(command, env=None, **_):
            seen.append(env['ESQ_PRINT_DOCX'])
            return done()

        with patch.object(printing.pdf, 'powershell', return_value=Path('powershell.exe')):
            self.assertTrue(printing.print_with_word(Path('C:/Receitas/Pão.docx'), run=run))
            self.assertEqual(seen, [str(Path('C:/Receitas/Pão.docx'))])
            missing = done(1, err=b'Retrieving the COM class factory failed 80040154')
            self.assertFalse(printing.print_with_word(Path('x.docx'), run=lambda *a, **k: missing))
            with self.assertRaises(AppError) as caught:
                printing.print_with_word(Path('x.docx'), run=lambda *a, **k: done(1))
            self.assertEqual(caught.exception.kind, 'print_failed')
        with patch.object(printing.pdf, 'powershell', return_value=None):
            self.assertFalse(printing.print_with_word(Path('x.docx')))


class SystemPrintingTests(unittest.TestCase):
    def test_printers_and_the_default(self):
        answers = {
            ('lpstat', '-e'): 'Sala\nEscritorio\n',
            ('lpstat', '-d'): 'system default destination: Escritorio\n',
        }

        def run(command, **_):
            return SimpleNamespace(returncode=0, stdout=answers[tuple(command)])

        self.assertEqual(printing.printers(run=run), (['Sala', 'Escritorio'], 'Escritorio'))
        answers[('lpstat', '-d')] = 'no system default destination\n'
        self.assertEqual(printing.printers(run=run), (['Sala', 'Escritorio'], 'Sala'))

        def broken(command, **_):
            raise FileNotFoundError('lpstat')

        self.assertEqual(printing.printers(run=broken), ([], None))

    def test_lp_command(self):
        self.assertEqual(
            printing.lp_command(Path('/tmp/a.pdf'), 'Sala', 3),
            ['lp', '-n', '3', '-d', 'Sala', '--', str(Path('/tmp/a.pdf'))],
        )
        self.assertEqual(printing.lp_command(Path('/tmp/a.pdf'), None, 99)[:3], ['lp', '-n', '20'])

    def test_pdf_in_a_temporary_folder_then_the_printer(self):
        calls = []

        def run(command, **_):
            calls.append(command)
            if command[0] == 'soffice':
                out = Path(command[command.index('--outdir') + 1])
                (out / 'Bolo.pdf').write_bytes(b'%PDF')
            return subprocess.CompletedProcess(command, 0, b'', b'')

        with tempfile.TemporaryDirectory() as d:
            docx = Path(d) / 'Bolo.docx'
            docx.write_bytes(b'x')
            with patch.object(printing.pdf, 'libreoffice', return_value=Path('soffice')):
                printing.print_document(docx, 'Sala', 2, run=run)
            self.assertEqual(
                sorted(p.name for p in Path(d).iterdir()), ['Bolo.docx']
            )  # nothing left beside it
        self.assertEqual(calls[1][:5], ['lp', '-n', '2', '-d', 'Sala'])

    def test_failures_are_plain(self):
        with patch.object(printing.pdf, 'libreoffice', return_value=None), self.assertRaises(AppError):
            printing.print_document(Path('x.docx'), None, 1)

        def no_pdf(command, **_):
            return subprocess.CompletedProcess(command, 1, b'', b'')

        with (
            patch.object(printing.pdf, 'libreoffice', return_value=Path('soffice')),
            self.assertRaises(AppError) as caught,
        ):
            printing.print_document(Path('x.docx'), None, 1, run=no_pdf)
        self.assertEqual(caught.exception.kind, 'print_failed')


if __name__ == '__main__':
    unittest.main()
