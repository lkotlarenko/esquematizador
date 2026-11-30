"""Automatic updates: finding releases, safe download/verify/stage, swap with rollback."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

from receitas.errors import AppError
from receitas.update import apply, installer
from receitas.update.release import Release, latest_release, notes_from_body, release_from_json
from receitas.update.version import is_newer, parse

PYZ_MAIN = b'import sys\nsys.exit(0 if "--check" in sys.argv else 3)\n'


def make_pyz(main=PYZ_MAIN):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('__main__.py', main)
    return buf.getvalue()


def make_release_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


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


def fake_release(version='9.9.9'):
    return Release(
        version=version,
        notes='• Novidades.',
        asset_name=f'Esquematizador_de_Receitas_{version}.zip',
        asset_url='https://example.test/release.zip',
        asset_size=0,
        checksums_url='https://example.test/SHA256SUMS.txt',
        page_url='https://example.test/release',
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
                    'name': 'Esquematizador_de_Receitas_3.2.0.zip',
                    'browser_download_url': 'https://x/a.zip',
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
        self.assertEqual(release.asset_size, 10)

    def test_unusable_releases_are_ignored(self):
        self.assertIsNone(release_from_json(self.payload(prerelease=True)))
        self.assertIsNone(release_from_json(self.payload(tag_name='nightly')))
        self.assertIsNone(release_from_json(self.payload(assets=[])))
        insecure = self.payload()
        insecure['assets'][0]['browser_download_url'] = 'http://x/a.zip'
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
        self.app = Path(t.name) / 'app'
        self.app.mkdir()
        (self.app / 'esquematizador.pyz').write_bytes(b'old program')
        (self.app / 'requirements.txt').write_text('requests\n')
        self.release = fake_release()
        self.archive = make_release_zip(
            {'esquematizador.pyz': make_pyz(), 'requirements.txt': 'requests\n', 'README.md': 'novo\n'}
        )

    def serve(self, archive=None, checksum=None, fail_after=None, length=None):
        archive = self.archive if archive is None else archive
        digest = checksum or hashlib.sha256(archive).hexdigest()

        def get(url, **kwargs):
            if url.endswith('SHA256SUMS.txt'):
                return FakeResponse(text=f'{digest}  {self.release.asset_name}\n', data=b'x')
            headers = {'content-length': str(length or len(archive))}
            return FakeResponse(archive, headers=headers, fail_after=fail_after)

        return patch('receitas.update.installer.requests.get', side_effect=get)

    def untouched(self):
        self.assertEqual((self.app / 'esquematizador.pyz').read_bytes(), b'old program')

    def test_prepare_downloads_verifies_stages_and_trials(self):
        steps = []
        with self.serve():
            work = installer.Installer(
                self.release,
                self.app,
                kind='pyz',
                platform='linux',
                progress=lambda f, t: steps.append(t),
                python=sys.executable,
            )
            staging = work.prepare()
        self.assertEqual(
            sorted(p.name for p in staging.iterdir()), ['README.md', 'esquematizador.pyz', 'requirements.txt']
        )
        self.assertIn('Conferindo o arquivo…', steps)
        self.assertTrue(steps[-1].startswith('Tudo pronto'))
        self.untouched()
        self.assertFalse(list(self.app.rglob('*.part')))

    def test_checksum_mismatch_changes_nothing(self):
        with self.serve(checksum='0' * 64):
            with self.assertRaises(AppError) as caught:
                installer.Installer(
                    self.release, self.app, kind='pyz', platform='linux', python=sys.executable
                ).prepare()
        self.assertEqual(caught.exception.kind, 'update_damaged')
        self.untouched()
        self.assertFalse(list((self.app / '.update').glob('staging-*')))

    def test_interrupted_download_leaves_no_partial_file(self):
        with self.serve(fail_after=1, length=len(self.archive)):
            with patch('receitas.update.installer.CHUNK', 8):
                with self.assertRaises(AppError) as caught:
                    installer.Installer(
                        self.release, self.app, kind='pyz', platform='linux', python=sys.executable
                    ).download()
        self.assertEqual(caught.exception.kind, 'update_offline')
        self.assertFalse(list(self.app.rglob('*.part')))
        self.untouched()

    def test_short_download_is_rejected(self):
        with self.serve(length=len(self.archive) + 100):
            with self.assertRaises(AppError):
                installer.Installer(
                    self.release, self.app, kind='pyz', platform='linux', python=sys.executable
                ).download()
        self.assertFalse(list(self.app.rglob('*.zip')))

    def test_cancel_stops_download(self):
        stop = threading.Event()
        stop.set()
        with self.serve():
            with self.assertRaises(AppError) as caught:
                installer.Installer(
                    self.release, self.app, kind='pyz', platform='linux', cancel=stop, python=sys.executable
                ).download()
        self.assertEqual(caught.exception.detail, 'cancelled by user')

    def test_unsafe_archive_entries_are_refused(self):
        evil = make_release_zip({'esquematizador.pyz': make_pyz(), '../fora.txt': 'x'})
        with self.serve(archive=evil):
            with self.assertRaises(AppError) as caught:
                installer.Installer(
                    self.release, self.app, kind='pyz', platform='linux', python=sys.executable
                ).prepare()
        self.assertEqual(caught.exception.kind, 'update_damaged')
        self.assertFalse((self.app.parent / 'fora.txt').exists())

    def test_failed_trial_start_changes_nothing(self):
        broken = make_release_zip(
            {'esquematizador.pyz': make_pyz(b'raise SystemExit(1)\n'), 'requirements.txt': 'requests\n'}
        )
        with self.serve(archive=broken):
            with self.assertRaises(AppError) as caught:
                installer.Installer(
                    self.release, self.app, kind='pyz', platform='linux', python=sys.executable
                ).prepare()
        self.assertEqual(caught.exception.kind, 'update_failed')
        self.untouched()

    def test_new_libraries_are_installed_only_when_needed(self):
        staging = self.app / 'stage'
        staging.mkdir()
        (staging / 'requirements.txt').write_text('requests\n')
        work = installer.Installer(
            self.release, self.app, kind='pyz', platform='linux', python=sys.executable
        )
        with patch('receitas.update.installer.subprocess.run') as run:
            work.prepare_dependencies(staging)
        run.assert_not_called()
        (staging / 'requirements.txt').write_text('requests\npillow\n')
        (staging / 'requirements-transcricao.txt').write_text('extra\n')
        results = [SimpleNamespace(returncode=0), SimpleNamespace(returncode=1)]
        with patch('receitas.update.installer.subprocess.run', side_effect=results) as run:
            work.prepare_dependencies(staging)  # optional extras may fail quietly
        self.assertEqual(run.call_count, 2)
        with patch('receitas.update.installer.subprocess.run', return_value=SimpleNamespace(returncode=1)):
            with self.assertRaises(AppError) as caught:
                work.prepare_dependencies(staging)
        self.assertEqual(caught.exception.kind, 'update_failed')

    def test_packaged_detection(self):
        self.assertTrue(installer.is_packaged('/x/esquematizador.pyz'))
        self.assertFalse(installer.is_packaged('/x/__main__.py'))


class ApplyTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        self.app = root / 'app'
        self.staging = root / 'staging'
        self.app.mkdir()
        self.staging.mkdir()
        for name in ('esquematizador.pyz', 'README.md'):
            (self.app / name).write_text('old ' + name)
            (self.staging / name).write_text('new ' + name)
        (self.staging / 'CHANGELOG.md').write_text('new file')
        (self.app / 'keep-me.txt').write_text('not part of the release')

    def test_swap_replaces_files_and_reopens(self):
        reopened = []
        ok = apply.apply_update(self.staging, self.app, 123, wait=lambda pid: True, launcher=reopened.append)
        self.assertTrue(ok)
        self.assertEqual((self.app / 'esquematizador.pyz').read_text(), 'new esquematizador.pyz')
        self.assertEqual((self.app / 'CHANGELOG.md').read_text(), 'new file')
        self.assertEqual((self.app / 'keep-me.txt').read_text(), 'not part of the release')
        self.assertEqual(reopened, [self.app])
        self.assertTrue(json.loads((self.app / '.update' / 'last-update.json').read_text())['ok'])

    def test_failure_midway_restores_everything(self):
        real_copy = apply.shutil.copy2
        calls = []

        def flaky(src, dst):
            calls.append(Path(src).name)
            if Path(dst).name == 'esquematizador.pyz.novo':
                raise PermissionError('locked')
            return real_copy(src, dst)

        reopened = []
        with patch('receitas.update.apply.shutil.copy2', side_effect=flaky):
            ok = apply.apply_update(
                self.staging, self.app, 1, wait=lambda pid: True, launcher=reopened.append
            )
        self.assertFalse(ok)
        self.assertEqual((self.app / 'README.md').read_text(), 'old README.md')
        self.assertEqual((self.app / 'esquematizador.pyz').read_text(), 'old esquematizador.pyz')
        self.assertFalse((self.app / 'CHANGELOG.md').exists())
        self.assertFalse(list(self.app.glob('*.novo')))
        self.assertEqual(reopened, [self.app], 'the old version is reopened')

    def test_nothing_happens_if_the_app_does_not_close(self):
        ok = apply.apply_update(self.staging, self.app, 1, wait=lambda pid: False, launcher=lambda d: None)
        self.assertFalse(ok)
        self.assertEqual((self.app / 'esquematizador.pyz').read_text(), 'old esquematizador.pyz')

    def test_wait_for_exit_of_finished_process(self):
        proc = subprocess.Popen([sys.executable, '-c', 'pass'])
        proc.wait()
        start = time.monotonic()
        self.assertTrue(apply.wait_for_exit(proc.pid, timeout=5))
        self.assertLess(time.monotonic() - start, 4)

    def test_cleanup_keeps_recent_work(self):
        work = self.app / '.update'
        (work / 'staging-1.0.0').mkdir(parents=True)
        (work / 'old.zip').write_text('x')
        apply.clean_old_work(self.app)
        self.assertTrue((work / 'staging-1.0.0').exists(), 'recent staging may still be in use')
        past = time.time() - 7200
        os.utime(work / 'staging-1.0.0', (past, past))
        os.utime(work / 'old.zip', (past, past))
        apply.clean_old_work(self.app)
        self.assertFalse((work / 'staging-1.0.0').exists())
        self.assertFalse((work / 'old.zip').exists())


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
