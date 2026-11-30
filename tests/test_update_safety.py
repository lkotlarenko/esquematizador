"""Update safety: a failed Windows update reopens the old version; leftovers are cleaned."""

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from receitas.errors import AppError
from receitas.update import installer
from receitas.update.installer import (
    UPDATE_FAILED_FLAG,
    WINDOWS_INSTALLER,
    Installer,
    clean_previous_version,
    powershell,
    windows_waiter,
)
from tests.test_native_updates import native_release

ACCENTED = "Pasta João D'Ávila"


def decoded(command):
    return base64.b64decode(command[-1]).decode('utf-16-le')


class WindowsHandoff(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name) / ACCENTED

    def installer(self, **kwargs):
        return Installer(
            native_release(**{WINDOWS_INSTALLER: b'x'}),
            self.root / 'Programs' / 'Esquematizador',
            kind=kwargs.pop('kind', 'windows'),
            work_dir=self.root / 'dados' / 'atualizacao',
            platform='win32',
            **kwargs,
        )

    def test_silent_install_with_log_and_reopen_on_failure(self):
        work = self.installer()
        with patch.object(installer, 'powershell', return_value=Path('powershell.exe')):
            command = work.windows_command(self.root / 'setup.exe')
        self.assertEqual(
            command[1:6], ['-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-EncodedCommand']
        )
        script = decoded(command)
        self.assertIn('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /RELAUNCH=1 /LOG="', script)
        self.assertIn("D''Ávila", script)  # the apostrophe is escaped, the accent kept
        self.assertIn('WaitForExit()', script)
        self.assertNotIn('-Wait ', script)  # would also wait for the reopened program
        self.assertIn('Esquematizador.exe', script)
        self.assertIn(UPDATE_FAILED_FLAG, script)

    def test_old_zip_copy_reopens_its_own_program(self):
        work = self.installer(kind='pyz')
        self.assertTrue(work.migrating)
        with patch.object(installer, 'powershell', return_value=Path('powershell.exe')):
            script = decoded(work.windows_command(self.root / 'setup.exe'))
        self.assertIn('esquematizador.pyz', script)
        self.assertNotIn('Esquematizador.exe', script)

    def test_without_powershell_the_installer_runs_directly(self):
        work = self.installer()
        with patch.object(installer, 'powershell', return_value=None):
            command = work.windows_command(self.root / 'setup.exe')
        self.assertEqual(command[0], self.root / 'setup.exe')
        self.assertIn('/RELAUNCH=1', command)

    def test_launch_apply_starts_the_helper_detached(self):
        work = self.installer()
        with (
            patch.object(installer, 'powershell', return_value=Path('powershell.exe')),
            patch('receitas.update.installer.subprocess.Popen') as popen,
        ):
            work.launch_apply(self.root / 'setup.exe', pid=10)
        self.assertEqual(popen.call_args.args[0][0], 'powershell.exe')


@unittest.skipUnless(os.name == 'nt' and powershell(), 'needs Windows PowerShell')
class WindowsHelperForReal(unittest.TestCase):
    """Runs the generated PowerShell on Windows, in a folder with spaces, accents and an apostrophe."""

    def run_helper(self, installer_args, exit_note):
        folder = Path(tempfile.mkdtemp()) / ACCENTED
        folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, folder.parent, True)
        marker = folder / 'reaberto.txt'
        reopen_script = folder / 'reabrir.py'
        reopen_script.write_text(
            f'import sys\nopen(r"{marker}", "w", encoding="utf-8").write(" ".join(sys.argv[1:]))\n',
            encoding='utf-8',
        )
        script = windows_waiter(Path(sys.executable), installer_args, [Path(sys.executable), reopen_script])
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        subprocess.run(
            [str(powershell()), '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
            check=True,
            timeout=120,
        )
        for _ in range(100):
            if marker.exists() and marker.read_text(encoding='utf-8'):
                return marker.read_text(encoding='utf-8')
            time.sleep(0.2)
        return None

    def test_failed_installer_reopens_old_version(self):
        # python.exe stands in for the installer: "-c exit(7)" fails like a broken install.
        note = self.run_helper(['-c', 'exit(7)'], 7)
        self.assertEqual(note, f'{UPDATE_FAILED_FLAG} 7')

    def test_successful_installer_reopens_nothing(self):
        self.assertIsNone(self.run_helper(['-c', 'exit(0)'], 0))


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


class ManualDownloadForZipCopies(unittest.TestCase):
    def test_zip_copy_on_mac_or_linux_without_zip_asset(self):
        from receitas.ui.updates import UpdatesMixin

        app = UpdatesMixin()
        release = native_release(**{WINDOWS_INSTALLER: b'x'})
        with (
            patch('receitas.ui.updates.installer.install_kind', return_value='pyz'),
            patch('receitas.ui.updates.sys.platform', 'linux'),
        ):
            self.assertTrue(app.needs_manual_download(release))
        with (
            patch('receitas.ui.updates.installer.install_kind', return_value='pyz'),
            patch('receitas.ui.updates.sys.platform', 'win32'),
        ):
            self.assertFalse(app.needs_manual_download(release))  # Windows moves to the installer
        with patch('receitas.ui.updates.installer.install_kind', return_value='appimage'):
            self.assertFalse(app.needs_manual_download(release))


if __name__ == '__main__':
    unittest.main()
