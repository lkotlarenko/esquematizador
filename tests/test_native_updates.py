"""Updates for the native installers: Windows (Inno Setup), macOS (.app) and Linux (AppImage)."""

import hashlib
import io
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from receitas.errors import AppError
from receitas.update import installer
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
        self.assertEqual(install_kind(frozen=False), 'source')
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / 'Esquematizador.exe'
            exe.touch()
            self.assertEqual(install_kind(executable=exe, frozen=True, platform='win32'), 'frozen')
            (Path(d) / 'unins000.exe').touch()
            self.assertEqual(install_kind(executable=exe, frozen=True, platform='win32'), 'windows')
        mac = '/Applications/Esquematizador.app/Contents/MacOS/Esquematizador'
        self.assertEqual(install_kind(executable=mac, frozen=True, platform='darwin'), 'macos')
        self.assertEqual(
            install_kind(executable='/x/E', frozen=True, platform='linux', environ={'APPIMAGE': '/a'}),
            'appimage',
        )
        self.assertEqual(install_kind(executable='/x/E', frozen=True, platform='linux', environ={}), 'frozen')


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
        self.assertIsNone(release.asset_for('frozen'), 'only installed copies update themselves')

    def test_release_without_checksums_or_downloads_is_ignored(self):
        self.assertIsNone(release_from_json(self.payload([WINDOWS_INSTALLER])))
        self.assertIsNone(release_from_json(self.payload(['SHA256SUMS.txt', 'outra-coisa.txt'])))


class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.exe = b'MZ fake installer'

    def installer(self, data=None):
        return Installer(
            native_release(**{WINDOWS_INSTALLER: data or self.exe}),
            self.root / 'app',
            kind='windows',
            work_dir=self.root / 'cache',
            platform='win32',
        )

    def test_hands_over_to_inno_setup_the_normal_windows_way(self):
        work = self.installer()
        with serve({WINDOWS_INSTALLER: self.exe}) as get:
            prepared = work.prepare()
        self.assertEqual(Path(prepared).read_bytes(), self.exe)
        self.assertEqual(Path(prepared).parent, self.root / 'cache')
        for call in get.call_args_list:  # the app says who it is to GitHub
            self.assertTrue(call.kwargs['headers']['User-Agent'].startswith('Esquematizador/'))
        with (
            patch.object(installer, 'shell_open') as shell_open,
            patch.object(installer.subprocess, 'Popen') as popen,
        ):
            work.launch_apply(prepared)
        popen.assert_not_called()  # no helper process of our own
        path, arguments, cwd = shell_open.call_args.args
        self.assertEqual((Path(path), Path(cwd)), (Path(prepared), self.root / 'cache'))
        for switch in ('/SP-', '/UPDATE=1', '/NORESTART', '/RELAUNCH=1'):
            self.assertIn(switch, arguments.split())
        self.assertIn('/LOG=', arguments)
        # Setup opens as its visible window and she clicks Instalar: no silent or message-hiding
        # switches (a program silently starting a downloaded installer looks like a dropper).
        for hidden in ('/SILENT', '/VERYSILENT', '/SUPPRESSMSGBOXES'):
            self.assertNotIn(hidden, arguments.split())
        self.assertEqual(sorted(p.name for p in (self.root / 'cache').iterdir()), [WINDOWS_INSTALLER])

    def test_corrupted_installer_is_refused(self):
        work = self.installer()

        def get(url, **kwargs):
            if url.endswith('SHA256SUMS.txt'):
                return FakeResponse(text=f'{"0" * 64}  {WINDOWS_INSTALLER}')
            return FakeResponse(self.exe)

        with patch('receitas.update.installer.requests.get', side_effect=get):
            with self.assertRaises(AppError) as caught:
                work.prepare()
        self.assertEqual(caught.exception.kind, 'update_damaged')
        self.assertFalse(list((self.root / 'cache').glob('*.exe')), 'nothing left to run')

    def test_wrong_size_or_not_a_program_is_refused(self):
        page = b'<html>Not Found</html>'
        for served, announced in ((self.exe + b'!', self.exe), (page, page)):
            with self.subTest(served=served[:10]):
                work = self.installer(announced)
                with serve({WINDOWS_INSTALLER: served}), self.assertRaises(AppError) as caught:
                    work.prepare()
                self.assertEqual(caught.exception.kind, 'update_damaged')
                self.assertFalse(list((self.root / 'cache').glob('*.exe')))

    def test_a_broken_signature_is_refused_but_unsigned_is_fine(self):
        for status, refused in (
            ('tampered', True),
            ('unsigned', False),
            ('signed', False),
            ('unverified', False),
        ):
            with self.subTest(status=status):
                work = self.installer()
                with (
                    serve({WINDOWS_INSTALLER: self.exe}),
                    patch.object(installer, 'authenticode', return_value=status),
                ):
                    if refused:
                        with self.assertRaises(AppError) as caught:
                            work.prepare()
                        self.assertEqual(caught.exception.detail, 'signature broken')
                    else:
                        self.assertTrue(Path(work.prepare()).is_file())

    def test_missing_download_for_this_install_is_a_friendly_error(self):
        with self.assertRaises(AppError) as caught:
            Installer(native_release(**{MACOS_INSTALLER: b'x'}), self.root, kind='windows', platform='win32')
        self.assertEqual(caught.exception.kind, 'update_failed')

    def test_downloads_go_to_the_per_user_cache(self):
        env = {'LOCALAPPDATA': r'D:\Dados\Local', 'XDG_CACHE_HOME': '/dados/cache'}
        self.assertEqual(
            installer.cache_dir('win32', env),
            Path(r'D:\Dados\Local') / 'EsquematizadorReceitas' / 'Atualizacao',
        )
        self.assertEqual(
            installer.cache_dir('linux', env), Path('/dados/cache/EsquematizadorReceitas/atualizacao')
        )
        self.assertIn('Caches', installer.cache_dir('darwin', env).parts)
        work = Installer(
            native_release(**{WINDOWS_INSTALLER: self.exe}), self.root, kind='windows', platform='win32'
        )
        self.assertEqual(work.work, installer.cache_dir('win32'))


class NoScriptsAnywhere(unittest.TestCase):
    """The patterns antivirus programs flag in updaters must never come back."""

    def test_updater_writes_and_runs_no_scripts_or_hidden_shells(self):
        source = Path(installer.__file__).read_text(encoding='utf-8')
        for smell in (
            'powershell',
            'EncodedCommand',
            'WindowStyle',
            'CREATE_NO_WINDOW',
            '/bin/sh',
            '.bat',
            '.cmd',
            '.ps1',
            'shell=True',
            'DETACHED_PROCESS',
        ):
            self.assertNotIn(smell, source)

    def test_inno_setup_closes_updates_and_reopens_by_itself(self):
        iss = (
            Path(__file__).resolve().parent.parent / 'installer' / 'windows' / 'esquematizador.iss'
        ).read_text(encoding='utf-8-sig')
        self.assertIn(
            'AppId={{74304290-27E4-4B3E-873F-6D823EC0678A}', iss
        )  # never changes: upgrades in place
        self.assertIn('CloseApplications=yes', iss)
        self.assertIn('RestartApplications=yes', iss)
        self.assertIn('Check: ShouldRelaunch', iss)
        self.assertIn('procedure DeinitializeSetup', iss)
        self.assertIn("'--update-failed 1'", iss)


@unittest.skipIf(os.name == 'nt', 'POSIX file modes')
class AppImageTests(unittest.TestCase):
    def tearDown(self):
        installer.PENDING_RELAUNCH.clear()

    def test_swaps_the_file_keeps_a_backup_and_starts_it_after_exit(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            current = root / LINUX_APPIMAGE
            current.write_bytes(b'old')
            new = b'\x7fELF new appimage'
            work = Installer(
                native_release(**{LINUX_APPIMAGE: new}),
                current,
                kind='appimage',
                work_dir=root / 'cache',
                platform='linux',
            )
            with serve({LINUX_APPIMAGE: new}):
                prepared = work.prepare()
            with patch.object(installer.subprocess, 'Popen') as popen:
                work.launch_apply(prepared)
            popen.assert_not_called()  # nothing waits in the background
            self.assertEqual(current.read_bytes(), new)
            self.assertTrue(current.stat().st_mode & stat.S_IXUSR, 'new AppImage is executable')
            self.assertEqual((root / (LINUX_APPIMAGE + '.anterior')).read_bytes(), b'old')
            self.assertEqual(installer.PENDING_RELAUNCH, [str(current)])
            with (
                patch.object(installer.sys, 'platform', 'linux'),
                patch.object(installer.os, 'execv') as execv,
            ):
                installer.relaunch_after_exit()
            execv.assert_called_once_with(str(current), [str(current)])
            self.assertEqual(installer.PENDING_RELAUNCH, [])

    def test_a_web_page_instead_of_an_appimage_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            page = b'<html>'
            work = Installer(
                native_release(**{LINUX_APPIMAGE: page}),
                Path(d) / 'a',
                kind='appimage',
                work_dir=Path(d),
                platform='linux',
            )
            with serve({LINUX_APPIMAGE: page}), self.assertRaises(AppError):
                work.prepare()


def disk_image():
    return b'\0' * 100 + b'koly' + b'\0' * 508  # a .dmg ends with its 512-byte "koly" trailer


class MacTests(unittest.TestCase):
    def tearDown(self):
        installer.PENDING_RELAUNCH.clear()

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.app = self.root / 'Applications' / 'Esquematizador.app'
        (self.app / 'Contents').mkdir(parents=True)
        (self.app / 'Contents' / 'versao').write_text('velha')
        self.work = Installer(
            native_release(**{MACOS_INSTALLER: disk_image()}),
            self.app,
            kind='macos',
            work_dir=self.root / 'cache',
            platform='darwin',
        )
        self.commands = []

    def run_fake(self, attach_ok=True):
        def run(command, **kwargs):
            self.commands.append(command)
            if command[:2] == ['hdiutil', 'attach']:
                return SimpleNamespace(returncode=0 if attach_ok else 1)
            if command[0] == 'ditto':
                staged = Path(command[2])
                (staged / 'Contents').mkdir(parents=True)
                (staged / 'Contents' / 'versao').write_text('nova')
            return SimpleNamespace(returncode=0)

        return run

    def test_swaps_the_app_with_a_rollback_copy_and_reopens_after_exit(self):
        with serve({MACOS_INSTALLER: disk_image()}):
            dmg = self.work.prepare()
        self.work._swap_mac_app(Path(dmg), run=self.run_fake())
        self.assertEqual((self.app / 'Contents' / 'versao').read_text(), 'nova')
        self.assertEqual(
            (self.app.with_name(self.app.name + '.anterior') / 'Contents' / 'versao').read_text(), 'velha'
        )
        self.assertTrue(
            all(isinstance(c, list) for c in self.commands), 'plain argument lists, never a shell line'
        )
        self.assertEqual(self.commands[-1][:2], ['hdiutil', 'detach'])
        self.assertEqual(installer.PENDING_RELAUNCH, ['open', '-n', str(self.app)])
        with (
            patch.object(installer.sys, 'platform', 'darwin'),
            patch.object(installer.subprocess, 'Popen') as popen,
        ):
            installer.relaunch_after_exit()
        self.assertEqual(popen.call_args.args[0], ['open', '-n', str(self.app)])
        self.assertFalse([p for p in (self.root / 'cache').rglob('*') if p.suffix in ('.sh', '.command')])

    def test_a_disk_image_that_wont_open_changes_nothing(self):
        with self.assertRaises(AppError):
            self.work._swap_mac_app(self.root / 'x.dmg', run=self.run_fake(attach_ok=False))
        self.assertEqual((self.app / 'Contents' / 'versao').read_text(), 'velha')
        self.assertEqual(installer.PENDING_RELAUNCH, [])


if __name__ == '__main__':
    unittest.main()
