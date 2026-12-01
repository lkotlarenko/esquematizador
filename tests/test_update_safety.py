"""Update safety: a failed Windows update reopens the old version; leftovers are cleaned."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from receitas.errors import AppError
from receitas.update import installer
from receitas.update.installer import (
    UPDATE_FAILED_FLAG,
    clean_previous_version,
)

ACCENTED = "Pasta João D'Ávila"


@unittest.skipUnless(sys.platform == 'win32', 'Windows signature check')
class WindowsSignature(unittest.TestCase):
    """The real WinVerifyTrust call: a signed program, and an unsigned one."""

    def test_python_is_signed_and_a_fresh_file_is_not(self):
        self.assertIn(installer.authenticode(Path(sys.executable)), ('signed', 'unverified'))
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / 'Esquematizador-Instalador-Windows.exe'
            fake.write_bytes(b'MZ' + b'\0' * 4000)
            self.assertEqual(installer.authenticode(fake), 'unsigned')


class Elsewhere(unittest.TestCase):
    @unittest.skipIf(sys.platform == 'win32', 'not Windows')
    def test_signature_check_says_unknown_outside_windows(self):
        self.assertEqual(installer.authenticode(Path(sys.executable)), 'unknown')


class FailedUpdateMessage(unittest.TestCase):
    def test_flag_shows_the_friendly_error(self):
        from receitas.ui.updates import UpdatesMixin

        with tempfile.TemporaryDirectory() as d:
            app = UpdatesMixin()
            app.home = Path(d)
            app.root = MagicMock()
            app.root.after.side_effect = lambda ms, fn: fn()
            with patch('receitas.ui.updates.feedback.show_error') as show:
                self.assertTrue(app.report_failed_update(['Esquematizador.exe', UPDATE_FAILED_FLAG, '5']))
            error = show.call_args.args[1]
            self.assertIsInstance(error, AppError)
            self.assertEqual(error.kind, 'update_failed')
            self.assertIn('5', error.detail)
            self.assertFalse(app.report_failed_update(['Esquematizador.exe']))


class PreviousVersionCleanup(unittest.TestCase):
    def test_appimage_and_mac_backups_are_removed(self):
        with tempfile.TemporaryDirectory() as d:
            image = Path(d) / 'Esquematizador-Linux.AppImage'
            image.write_bytes(b'new')
            Path(str(image) + '.anterior').write_bytes(b'old')
            self.assertEqual(
                clean_previous_version('appimage', image), ['Esquematizador-Linux.AppImage.anterior']
            )
            self.assertTrue(image.exists())
            app = Path(d) / 'Esquematizador.app'
            (app / 'Contents').mkdir(parents=True)
            (Path(str(app) + '.anterior') / 'Contents').mkdir(parents=True)
            self.assertEqual(clean_previous_version('macos', app), ['Esquematizador.app.anterior'])
            self.assertTrue(app.is_dir())

    def test_other_kinds_are_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            keep = Path(d) / 'Esquematizador.anterior'
            keep.write_bytes(b'x')
            self.assertEqual(clean_previous_version('windows', Path(d) / 'Esquematizador'), [])
            self.assertTrue(keep.exists())


if __name__ == '__main__':
    unittest.main()
