"""Updates for the native installers: Windows (Inno Setup), macOS (.app) and Linux (AppImage)."""

import hashlib
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.errors import AppError
from receitas.update.installer import (
    LINUX_APPIMAGE,
    MACOS_INSTALLER,
    WINDOWS_INSTALLER,
    Installer,
    install_kind,
)
from receitas.update.release import Release, release_from_json


class FakeResponse:
    def __init__(self, data=b'', text=None):
        self.data = data
        self.ok = True
        self.status_code = 200
        self.text = text if text is not None else ''
        self.headers = {'content-length': str(len(data))}

    def iter_content(self, size):
        stream = io.BytesIO(self.data)
        while chunk := stream.read(size):
            yield chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def native_release(**assets):
    downloads = {name: (f'https://example.test/{name}', len(data)) for name, data in assets.items()}
    return Release(
        version='9.9.9',
        notes='• Novidades.',
        asset_name='',
        asset_url='',
        asset_size=0,
        checksums_url='https://example.test/SHA256SUMS.txt',
        page_url='https://example.test/release',
        assets=downloads,
    )


def serve(files):
    sums = '\n'.join(f'{hashlib.sha256(data).hexdigest()}  {name}' for name, data in files.items())

    def get(url, **kwargs):
        name = url.rsplit('/', 1)[-1]
        if name == 'SHA256SUMS.txt':
            return FakeResponse(text=sums)
        return FakeResponse(files[name])

    return patch('receitas.update.installer.requests.get', side_effect=get)


class InstallKindTests(unittest.TestCase):
    def test_detects_each_layout(self):
        self.assertEqual(install_kind('/x/esquematizador.pyz'), 'pyz')
        self.assertEqual(install_kind('/x/__main__.py', frozen=False), 'source')
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / 'Esquematizador.exe'
            exe.touch()
            self.assertEqual(install_kind('x', executable=exe, frozen=True, platform='win32'), 'frozen')
            (Path(d) / 'unins000.exe').touch()
            self.assertEqual(install_kind('x', executable=exe, frozen=True, platform='win32'), 'windows')
        mac = '/Applications/Esquematizador.app/Contents/MacOS/Esquematizador'
        self.assertEqual(install_kind('x', executable=mac, frozen=True, platform='darwin'), 'macos')
        self.assertEqual(
            install_kind('x', executable='/x/E', frozen=True, platform='linux', environ={'APPIMAGE': '/a'}),
            'appimage',
        )
        self.assertEqual(
            install_kind('x', executable='/x/E', frozen=True, platform='linux', environ={}), 'frozen'
        )


class NativeReleaseTests(unittest.TestCase):
    def payload(self, names):
        assets = [{'name': n, 'browser_download_url': f'https://x/{n}', 'size': 5} for n in names]
        return {'tag_name': 'v3.2.0', 'body': 'Notas', 'assets': assets}

    def test_installer_only_release_is_usable(self):
        release = release_from_json(
            self.payload([WINDOWS_INSTALLER, MACOS_INSTALLER, LINUX_APPIMAGE, 'SHA256SUMS.txt'])
        )
        self.assertEqual(
            release.asset_for('windows'), (WINDOWS_INSTALLER, f'https://x/{WINDOWS_INSTALLER}', 5)
        )
        self.assertEqual(release.asset_for('appimage')[0], LINUX_APPIMAGE)
        self.assertIsNone(release.asset_for('pyz'), 'no ZIP in this release')

    def test_bridge_release_serves_old_zip_installs(self):
        release = release_from_json(
            self.payload(['Esquematizador_de_Receitas_3.2.0.zip', WINDOWS_INSTALLER, 'SHA256SUMS.txt'])
        )
        self.assertEqual(release.asset_for('pyz')[0], 'Esquematizador_de_Receitas_3.2.0.zip')

    def test_release_without_checksums_or_downloads_is_ignored(self):
        self.assertIsNone(release_from_json(self.payload([WINDOWS_INSTALLER])))
        self.assertIsNone(release_from_json(self.payload(['SHA256SUMS.txt', 'outra-coisa.txt'])))


class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.exe = b'MZ fake installer'

    def test_downloads_verifies_and_runs_silently_with_relaunch(self):
        release = native_release(**{WINDOWS_INSTALLER: self.exe})
        work = Installer(
            release, self.root / 'app', kind='windows', work_dir=self.root / 'dados', platform='win32'
        )
        with serve({WINDOWS_INSTALLER: self.exe}):
            prepared = work.prepare()
        self.assertEqual(Path(prepared).read_bytes(), self.exe)
        self.assertTrue(str(prepared).startswith(str(self.root / 'dados')), 'downloads go to the data folder')
        with (
            patch('receitas.update.installer.subprocess.Popen') as popen,
            patch(
                'receitas.update.installer.powershell', return_value=None
            ),  # direct form; helper: test_update_safety
        ):
            work.launch_apply(prepared, pid=42)
        args = popen.call_args.args[0]
        self.assertEqual(args[0], str(prepared))
        for flag in ('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/RELAUNCH=1'):
            self.assertIn(flag, args)

    def test_corrupted_installer_is_refused(self):
        release = native_release(**{WINDOWS_INSTALLER: self.exe})
        work = Installer(
            release, self.root / 'app', kind='windows', work_dir=self.root / 'dados', platform='win32'
        )

        def get(url, **kwargs):
            if url.endswith('SHA256SUMS.txt'):
                return FakeResponse(text=f'{"0" * 64}  {WINDOWS_INSTALLER}')
            return FakeResponse(self.exe)

        with patch('receitas.update.installer.requests.get', side_effect=get):
            with self.assertRaises(AppError) as caught:
                work.prepare()
        self.assertEqual(caught.exception.kind, 'update_damaged')
        self.assertFalse(list((self.root / 'dados').glob('*.exe')), 'nothing left to run')

    def test_old_zip_install_on_windows_moves_to_the_installer(self):
        release = native_release(**{WINDOWS_INSTALLER: self.exe})
        work = Installer(
            release, self.root / 'app', kind='pyz', work_dir=self.root / 'dados', platform='win32'
        )
        self.assertEqual(work.kind, 'windows')
        self.assertEqual(work.asset_name, WINDOWS_INSTALLER)

    def test_missing_download_for_this_install_is_a_friendly_error(self):
        with self.assertRaises(AppError) as caught:
            Installer(native_release(**{MACOS_INSTALLER: b'x'}), self.root, kind='windows', platform='win32')
        self.assertEqual(caught.exception.kind, 'update_failed')


@unittest.skipIf(os.name == 'nt', 'POSIX file modes')
class AppImageTests(unittest.TestCase):
    def test_swaps_the_file_keeps_a_backup_and_reopens_after_exit(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            current = root / LINUX_APPIMAGE
            current.write_bytes(b'old')
            new = b'new appimage'
            work = Installer(
                native_release(**{LINUX_APPIMAGE: new}),
                current,
                kind='appimage',
                work_dir=root / 'dados',
                platform='linux',
            )
            with serve({LINUX_APPIMAGE: new}):
                prepared = work.prepare()
            with patch('receitas.update.installer.subprocess.Popen') as popen:
                work.launch_apply(prepared, pid=4242)
            self.assertEqual(current.read_bytes(), new)
            self.assertTrue(current.stat().st_mode & stat.S_IXUSR, 'new AppImage is executable')
            self.assertEqual((root / (LINUX_APPIMAGE + '.anterior')).read_bytes(), b'old')
            args = popen.call_args.args[0]
            self.assertEqual(args[:2], ['/bin/sh', '-c'])
            self.assertIn('kill -0 4242', args[2])
            self.assertIn(str(current), args[2])


class MacTests(unittest.TestCase):
    def test_swap_script_waits_mounts_copies_with_backup_and_reopens(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / 'Applications' / 'Esquematizador.app'
            work = Installer(
                native_release(**{MACOS_INSTALLER: b'dmg'}),
                app,
                kind='macos',
                work_dir=Path(d) / 'dados',
                platform='darwin',
            )
            script = work.mac_swap_script(Path(d) / 'dados' / MACOS_INSTALLER, 77)
            lines = script.splitlines()
            self.assertIn('kill -0 77', lines[1])
            attach = next(i for i, line in enumerate(lines) if 'hdiutil attach -nobrowse -readonly' in line)
            self.assertTrue(lines[attach].startswith('if ! hdiutil attach'))
            # A failed mount reopens the old app instead of leaving it closed.
            self.assertTrue(lines[attach + 1].strip().startswith('open '))
            self.assertEqual(lines[attach + 2].strip(), 'exit 1')
            self.assertTrue(any(line.startswith('hdiutil detach') for line in lines[:attach]))
            self.assertTrue(any('ditto' in line for line in lines))
            self.assertIn('|| mv', script, 'restores the old app if the swap fails')
            self.assertTrue(lines[-1].startswith('open '))
            (Path(d) / 'dados').mkdir()
            with patch('receitas.update.installer.subprocess.Popen') as popen:
                work.launch_apply(Path(d) / 'dados' / MACOS_INSTALLER, pid=77)
            self.assertEqual(popen.call_args.args[0][0], '/bin/sh')
            self.assertTrue((Path(d) / 'dados' / 'atualizar.sh').is_file())


class MigrationOfferTests(unittest.TestCase):
    def setUp(self):
        try:
            from receitas.ui.updates import UpdatesMixin
        except ImportError:
            self.skipTest('Tk is not installed')
        self.mixin = UpdatesMixin()

    def test_only_old_zip_installs_on_windows_get_the_offer(self):
        release = native_release(**{WINDOWS_INSTALLER: b'x'})
        with (
            patch('receitas.ui.updates.installer.install_kind', return_value='pyz'),
            patch.object(sys, 'platform', 'win32'),
        ):
            self.assertTrue(self.mixin.migration_available(release))
            self.assertFalse(self.mixin.migration_available(native_release(**{MACOS_INSTALLER: b'x'})))
        with (
            patch('receitas.ui.updates.installer.install_kind', return_value='windows'),
            patch.object(sys, 'platform', 'win32'),
        ):
            self.assertFalse(self.mixin.migration_available(release))
        with (
            patch('receitas.ui.updates.installer.install_kind', return_value='pyz'),
            patch.object(sys, 'platform', 'linux'),
        ):
            self.assertFalse(self.mixin.migration_available(release))
