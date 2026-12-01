"""Automatic updates: finding releases, safe download/verify/stage, swap with rollback."""

import hashlib
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

from receitas.errors import AppError
from receitas.update import installer
from receitas.update.release import Release, latest_release, notes_from_body, release_from_json
from receitas.update.version import is_newer, parse


class FakeResponse:
    def __init__(self, data=b'', status=200, text=None, headers=None, json_data=None, fail_after=None):
        self.data = data
        self.status_code = status
        self.ok = 200 <= status < 300
        self.text = text if text is not None else data.decode('utf-8', 'ignore')
        self.headers = headers if headers is not None else {'content-length': str(len(data))}
        self._json = json_data
        self.fail_after = fail_after

    def iter_content(self, size):
        for i in range(0, len(self.data), size):
            if self.fail_after is not None and i >= self.fail_after:
                raise requests.ConnectionError('dropped')
            yield self.data[i : i + size]

    def json(self):
        if self._json is None:
            raise ValueError('no json')
        return self._json

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


APPIMAGE = 'Esquematizador-Linux.AppImage'


def fake_release(version='9.9.9', size=0):
    return Release(
        version=version,
        notes='• Novidades.',
        checksums_url='https://example.test/SHA256SUMS.txt',
        page_url='https://example.test/release',
        assets={APPIMAGE: ('https://example.test/' + APPIMAGE, size)},
    )


class VersionTests(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(parse('v3.1.0'), (3, 1, 0))
        self.assertEqual(parse('3.2'), (3, 2, 0))
        self.assertTrue(is_newer('3.10.0', '3.9.9'))
        self.assertFalse(is_newer('3.1.0', '3.1.0'))
        self.assertFalse(is_newer('not-a-version', '1.0.0'))
        with self.assertRaises(ValueError):
            parse('3.1.0-beta')


class ReleaseTests(unittest.TestCase):
    def payload(self, **changes):
        data = {
            'tag_name': 'v3.2.0',
            'body': '## O que mudou\n- **Telas** novas\n- [Guia](https://example.test)\n\n---\n\nTechnical list',
            'html_url': 'https://github.com/example/releases/tag/v3.2.0',
            'assets': [
                {
                    'name': 'Esquematizador-Linux.AppImage',
                    'browser_download_url': 'https://x/a.AppImage',
                    'size': 10,
                },
                {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://x/SHA256SUMS.txt'},
            ],
        }
        data.update(changes)
        return data

    def test_notes_are_plain_and_stop_before_technical_part(self):
        notes = notes_from_body(self.payload()['body'])
        self.assertEqual(notes, 'O que mudou\n• Telas novas\n• Guia')
        self.assertEqual(notes_from_body(''), 'Melhorias e correções.')

    def test_valid_release(self):
        release = release_from_json(self.payload())
        self.assertEqual(release.version, '3.2.0')
        self.assertEqual(
            release.asset_for('appimage'), ('Esquematizador-Linux.AppImage', 'https://x/a.AppImage', 10)
        )
        self.assertIsNone(release.asset_for('windows'))

    def test_unusable_releases_are_ignored(self):
        self.assertIsNone(release_from_json(self.payload(prerelease=True)))
        self.assertIsNone(release_from_json(self.payload(tag_name='nightly')))
        self.assertIsNone(release_from_json(self.payload(assets=[])))
        insecure = self.payload()
        insecure['assets'][0]['browser_download_url'] = 'http://x/a.AppImage'
        self.assertIsNone(release_from_json(insecure))

    def test_latest_release_errors_are_friendly(self):
        with patch('receitas.update.release.requests.get', side_effect=requests.ConnectionError('boom')):
            with self.assertRaises(AppError) as caught:
                latest_release()
        self.assertEqual(caught.exception.kind, 'offline')
        with patch('receitas.update.release.requests.get', return_value=FakeResponse(status=404)):
            self.assertIsNone(latest_release())
        with patch(
            'receitas.update.release.requests.get', return_value=FakeResponse(json_data=self.payload())
        ):
            self.assertEqual(latest_release().version, '3.2.0')


class InstallerTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.app = Path(t.name) / APPIMAGE
        self.app.write_bytes(b'old program')
        self.release = fake_release()
        self.new = b'\x7fELF' + b'new program ' * 100  # starts like a real Linux program

    def serve(self, data=None, checksum=None, fail_after=None, length=None):
        data = self.new if data is None else data
        digest = checksum or hashlib.sha256(data).hexdigest()

        def get(url, **kwargs):
            if url.endswith('SHA256SUMS.txt'):
                return FakeResponse(text=f'{digest}  {APPIMAGE}\n', data=b'x')
            headers = {'content-length': str(length or len(data))}
            return FakeResponse(data, headers=headers, fail_after=fail_after)

        return patch('receitas.update.installer.requests.get', side_effect=get)

    def make(self, **kwargs):
        kwargs.setdefault('work_dir', self.app.parent / '.update')  # never the real cache folder
        return installer.Installer(self.release, self.app, kind='appimage', platform='linux', **kwargs)

    def untouched(self):
        self.assertEqual(self.app.read_bytes(), b'old program')

    def test_prepare_downloads_and_verifies(self):
        steps = []
        with self.serve():
            prepared = self.make(progress=lambda f, t: steps.append(t)).prepare()
        self.assertEqual(Path(prepared).read_bytes(), self.new)
        self.assertIn('Conferindo o arquivo…', steps)
        self.assertTrue(steps[-1].startswith('Tudo pronto'))
        self.untouched()
        self.assertFalse(list(self.app.parent.rglob('*.part')))

    def test_checksum_mismatch_changes_nothing(self):
        with self.serve(checksum='0' * 64):
            with self.assertRaises(AppError) as caught:
                self.make().prepare()
        self.assertEqual(caught.exception.kind, 'update_damaged')
        self.untouched()
        self.assertFalse(list((self.app.parent / '.update').glob(APPIMAGE)))

    def test_interrupted_download_leaves_no_partial_file(self):
        with self.serve(fail_after=1, length=len(self.new)):
            with patch('receitas.update.installer.CHUNK', 8):
                with self.assertRaises(AppError) as caught:
                    self.make().download()
        self.assertEqual(caught.exception.kind, 'update_offline')
        self.assertFalse(list(self.app.parent.rglob('*.part')))
        self.untouched()

    def test_short_download_is_rejected(self):
        with self.serve(length=len(self.new) + 100):
            with self.assertRaises(AppError):
                self.make().download()
        self.assertFalse(list((self.app.parent / '.update').glob(APPIMAGE)))

    def test_cancel_stops_download(self):
        stop = threading.Event()
        stop.set()
        with self.serve():
            with self.assertRaises(AppError) as caught:
                self.make(cancel=stop).download()
        self.assertEqual(caught.exception.detail, 'cancelled by user')

    def test_a_release_without_this_kind_of_file_is_refused(self):
        with self.assertRaises(AppError) as caught:
            installer.Installer(self.release, self.app, kind='windows', platform='win32')
        self.assertEqual(caught.exception.kind, 'update_failed')

    def test_packaged_detection(self):
        self.assertEqual(installer.install_kind(frozen=False), 'source')
        self.assertEqual(
            installer.install_kind(frozen=True, platform='linux', environ={'APPIMAGE': '/x'}), 'appimage'
        )
        self.assertEqual(
            installer.install_kind(executable='/A/E.app/Contents/MacOS/E', frozen=True, platform='darwin'),
            'macos',
        )
        self.assertEqual(installer.install_kind(frozen=True, platform='linux', environ={}), 'frozen')
        with patch.object(installer, 'install_kind', return_value='source'):
            self.assertFalse(installer.is_packaged())
        with patch.object(installer, 'install_kind', return_value='appimage'):
            self.assertTrue(installer.is_packaged())


class UpdateScheduleTests(unittest.TestCase):
    def setUp(self):
        try:
            from receitas.ui.updates import UpdatesMixin
        except ImportError:
            self.skipTest('Tk is not installed')
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        scheduled = self.scheduled = []
        root = SimpleNamespace(after=lambda ms, fn: scheduled.append(ms))

        class Dummy(UpdatesMixin):
            pass

        self.app = Dummy()
        self.app.home = Path(t.name)
        self.app.root = root
        self.app.settings = {'auto_update_check': True}

    def test_daily_check_respects_toggle_and_packaging(self):
        with patch('receitas.ui.updates.installer.is_packaged', return_value=False):
            self.assertFalse(self.app.schedule_update_check())
        with patch('receitas.ui.updates.installer.is_packaged', return_value=True):
            self.app.settings['auto_update_check'] = False
            self.assertFalse(self.app.schedule_update_check())
            self.app.settings['auto_update_check'] = True
            self.assertTrue(self.app.schedule_update_check())
            self.app.save_update_state(last_check=datetime.now().isoformat())
            self.assertFalse(self.app.schedule_update_check(), 'already checked today')
            self.app.save_update_state(last_check=(datetime.now() - timedelta(days=2)).isoformat())
            self.assertTrue(self.app.schedule_update_check())
        self.assertEqual(len(self.scheduled), 2)

    def test_later_snoozes_one_version_for_a_day(self):
        until = (datetime.now() + timedelta(days=1)).isoformat()
        self.app.save_update_state(snoozed_version='9.0.0', snoozed_until=until)
        self.assertTrue(self.app.snoozed('9.0.0'))
        self.assertFalse(self.app.snoozed('9.1.0'))
        self.assertFalse(self.app.snoozed('9.0.0', now=datetime.now() + timedelta(days=2)))
