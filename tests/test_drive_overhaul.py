"""Google Drive: finding Drive for desktop, testing, retries and plain errors."""

import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest.mock import MagicMock, patch

from receitas.services import drive as d
from receitas.services.http import ServiceError


class Detection(unittest.TestCase):
    def test_windows_drive_letter_and_old_layout(self):
        present = {str(Path('G:\\') / 'Meu Drive'), str(Path('/home/x') / 'Google Drive')}
        found = d.detect_sync_folders(
            system='win32', home='/home/x', drive_letters='DEFG', exists=lambda p: str(p) in present
        )
        self.assertEqual(
            [str(p) for p in found], [str(Path('G:\\') / 'Meu Drive'), str(Path('/home/x') / 'Google Drive')]
        )

    def test_mac_cloudstorage(self):
        with tempfile.TemporaryDirectory() as home:
            account = Path(home) / 'Library' / 'CloudStorage' / 'GoogleDrive-conta'
            (account / 'My Drive').mkdir(parents=True)
            found = d.detect_sync_folders(system='darwin', home=home)
        self.assertEqual(found, [account / 'My Drive'])

    def test_linux_and_nothing_installed(self):
        self.assertEqual(d.detect_sync_folders(system='linux', home='/nada'), [])
        self.assertEqual(
            d.detect_sync_folders(system='win32', home='/nada', drive_letters='G', exists=lambda p: False), []
        )

    def test_names(self):
        self.assertEqual(d.suggested_folder(Path('/x/Meu Drive')), Path('/x/Meu Drive/Receitas'))
        self.assertEqual(d.describe_folder(Path('/x/Meu Drive/Receitas')), 'Meu Drive › Receitas')
        self.assertEqual(d.describe_folder(PureWindowsPath('G:/Meu Drive/Receitas')), 'Meu Drive › Receitas')


class SyncFolder(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def test_testar_envio(self):
        target = self.root / 'Meu Drive' / 'Receitas'
        target.parent.mkdir()
        self.assertEqual(d.test_sync(target), 'Meu Drive › Receitas')
        self.assertTrue(target.is_dir())
        self.assertEqual(list(target.iterdir()), [])  # the test file is removed
        with self.assertRaises(ServiceError) as caught:
            d.test_sync(self.root / 'nao' / 'existe')
        self.assertEqual(caught.exception.kind, 'drive_folder')

    def test_copy_creates_receitas_and_retries_a_held_file(self):
        doc = self.root / 'Bolo.docx'
        doc.write_bytes(b'docx')
        target = self.root / 'Meu Drive' / 'Receitas'
        target.parent.mkdir()
        real = d._sync_local
        calls = []

        def flaky(*a):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError('held by Drive')
            return real(*a)

        waits = []
        with patch.object(d, '_sync_local', side_effect=flaky):
            out = d.sync_local(doc, target, '2026-11-30', sleep=waits.append)
        self.assertTrue(Path(out).is_file())
        self.assertEqual(len(calls), 3)
        self.assertEqual(waits, [0.6, 1.2])

    def test_gives_up_after_retries(self):
        with patch.object(d, '_sync_local', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                d.sync_local(self.root / 'x.docx', self.root, '2026-11-30', sleep=lambda s: None)


class FakeHttpError(Exception):
    def __init__(self, status, content=b''):
        super().__init__(status)
        self.resp = MagicMock(status=status)
        self.content = content


class Errors(unittest.TestCase):
    def test_mapping(self):
        RefreshError = type('RefreshError', (Exception,), {})
        cases = [
            (RefreshError(), 'drive_not_connected'),
            (FakeHttpError(401), 'drive_not_connected'),
            (FakeHttpError(403, b'{"reason": "storageQuotaExceeded"}'), 'drive_full'),
            (FakeHttpError(404), 'drive_folder'),
            (FakeHttpError(429), 'busy'),
            (FakeHttpError(403, b'userRateLimitExceeded'), 'busy'),
            (FakeHttpError(503), 'service_down'),
            (FakeHttpError(400), 'drive_failed'),
            (ConnectionError(), 'offline'),
            (ValueError('x'), 'drive_failed'),
        ]
        for exc, kind in cases:
            with self.subTest(kind=kind, exc=type(exc).__name__):
                self.assertEqual(d.api_error(exc).kind, kind)


def fake_drive(get_error=None):
    drive = MagicMock()
    files = drive.files.return_value
    if get_error:
        files.get.return_value.execute.side_effect = get_error
    files.list.return_value.execute.return_value = {'files': []}
    files.create.return_value.execute.return_value = {
        'id': 'novo',
        'webViewLink': 'https://drive.google.com/x',
    }
    return drive, files


class ApiFolder(unittest.TestCase):
    def test_unreachable_link_falls_back_to_folder_by_name(self):
        drive, files = fake_drive(get_error=FakeHttpError(404))
        folder = d.target_folder(
            drive,
            {
                'drive_parent': 'https://drive.google.com/drive/folders/abc',
                'drive_folder_name': 'Minhas receitas',
            },
        )
        self.assertEqual(folder, 'novo')
        body = files.create.call_args.kwargs['body']
        self.assertEqual(body['name'], 'Minhas receitas')

    def test_every_call_is_retried(self):
        drive, files = fake_drive()
        answer = files.create.return_value.execute.return_value
        busy = FakeHttpError(503)
        files.create.return_value.execute.side_effect = [busy, answer, busy, answer, busy, answer]
        with tempfile.TemporaryDirectory() as t:
            doc = Path(t) / 'Bolo.docx'
            doc.write_bytes(b'x')
            with patch.object(d.time, 'sleep') as slept:
                d.upload_drive(
                    doc,
                    {'drive_folder_name': 'Receitas', 'drive_convert': False},
                    '2026-11-30',
                    str(Path(t) / 'token'),
                    'id',
                    drive=drive,
                )
            # Only the folder ids are remembered, next to the token (for "Abrir pasta das receitas").
            self.assertTrue((Path(t) / d.FOLDERS_FILE).is_file())
        self.assertEqual(files.create.return_value.execute.call_count, 6)  # two folders and the document
        self.assertEqual(slept.call_count, 3)

    def test_test_api_creates_and_removes(self):
        drive, files = fake_drive()
        self.assertEqual(d.test_api({'drive_folder_name': 'Receitas'}, 'token', drive=drive), 'Receitas')
        files.delete.assert_called_once()

    def test_upload_errors_are_plain(self):
        drive, files = fake_drive()
        files.create.return_value.execute.side_effect = FakeHttpError(403, b'storageQuotaExceeded')
        with tempfile.TemporaryDirectory() as t:
            doc = Path(t) / 'Bolo.docx'
            doc.write_bytes(b'x')
            with self.assertRaises(ServiceError) as caught:
                d.upload_drive(
                    doc,
                    {'drive_folder_name': 'Receitas', 'drive_convert': False},
                    '2026-11-30',
                    str(Path(t) / 'token'),
                    'id',
                    drive=drive,
                )
        self.assertEqual(caught.exception.kind, 'drive_full')


if __name__ == '__main__':
    unittest.main()
