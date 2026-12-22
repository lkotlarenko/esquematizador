"""3.23: Envio direto sends a wave of documents quickly and safely — folders found once, the day's
folder listed once, a few documents at a time — and still never makes a "(2)" copy."""

from __future__ import annotations

import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.services import drive as d
from receitas.services.http import ServiceError
from receitas.ui.workers.uploads import UploadsMixin
from tests.fake_drive import FakeDrive

ISO = '2026-12-20'
SETTINGS = {'drive_mode': 'api', 'drive_convert': True, 'drive_parent': '', 'drive_folder_name': 'Receitas'}


class Host(UploadsMixin):
    """Just what the upload worker needs from the window."""

    def __init__(self, token: Path) -> None:
        self.token = token
        self.home = token.parent
        self.stop = threading.Event()
        self.events: queue.Queue = queue.Queue()
        self.emitted: list[tuple[str, dict]] = []
        self.notices: list[str] = []

    def emit(self, r):
        self.emitted.append((threading.current_thread().name, dict(r)))

    def notice(self, kind='', message=''):
        self.notices.append(kind)


class Wave(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.token = self.home / 'token.json'
        self.drive = FakeDrive()

    def tearDown(self):
        self.tmp.cleanup()

    def docs(self, n, prefix='Receita'):
        rows = []
        for i in range(n):
            path = self.home / f'{prefix} {i + 1}.docx'
            path.write_bytes(f'documento {prefix} {i}'.encode())
            rows.append(
                {
                    'id': f'video{i:06d}',
                    'name': f'{prefix} {i + 1}',
                    'file': str(path),
                    'uploaded': '',
                    'note': '',
                }
            )
        return rows

    def run_wave(self, rows, host=None):
        host = host or Host(self.token)
        with patch('receitas.ui.workers.uploads.sign_in', return_value=self.drive):
            host.upload_worker(rows, dict(SETTINGS), {}, ISO)
        return host

    def day_folder(self):
        return next(f['id'] for f in self.drive.store.values() if f['name'] == d.day_name(ISO))

    def test_folders_are_found_once_and_the_day_is_listed_once(self):
        rows = self.docs(8)
        host = self.run_wave(rows)
        self.assertEqual(self.drive.calls.count('create'), 2 + 8)  # 2 folders, then the 8 documents
        self.assertEqual(self.drive.calls.count('list'), 3)  # main folder, day folder, its contents
        self.assertEqual(len(self.drive.in_folder(self.day_folder())), 8)
        self.assertTrue(all(r['status'] == 'uploaded' for _, r in host.emitted))
        self.assertEqual(
            {name for name, _ in host.emitted}, {threading.current_thread().name}
        )  # only the coordinator saves

    def test_a_few_at_a_time_and_faster_than_one_by_one(self):
        self.drive.delay = 0.2  # long enough that a slow test computer's own overhead hardly counts
        rows = self.docs(9)
        started = time.monotonic()
        self.run_wave(rows)
        took = time.monotonic() - started
        self.assertLessEqual(self.drive.most, d.PARALLEL_UPLOADS)
        self.assertGreater(self.drive.most, 1)
        # 5 requests for the folders, then 9 documents three at a time (~0.8 s); one by one, every
        # request waits its 0.1 s in turn. Measured against that, so a slow test computer still passes.
        one_by_one = len(self.drive.calls) * self.drive.delay
        self.assertLess(took, one_by_one * 0.8, (took, one_by_one))

    def test_progress_says_which_document_is_going(self):
        host = self.run_wave(self.docs(3))
        said = [v for k, v in list(host.events.queue) if k == 'working']
        self.assertEqual(said[0], 'Enviando para o Google Drive (1 de 3)…')
        self.assertIn('Enviando para o Google Drive (3 de 3)…', said)

    def test_partial_failure_then_only_the_failed_ones_again_and_never_a_copy(self):
        rows = self.docs(5)
        self.run_wave(self.docs(1, 'Antes'))  # the folders exist already
        self.drive.fail['create'] = [1, ServiceError('drive_full', detail='storage quota exceeded')]
        host = self.run_wave(rows)
        failed = [r for _, r in host.emitted if r['status'] == 'upload_error']
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]['error_kind'], 'drive_full')
        again = [r for r in rows if r['id'] == failed[0]['id']]
        self.run_wave(again)
        names = [f['name'] for f in self.drive.in_folder(self.day_folder())]
        self.assertEqual(
            sorted(names), sorted(['Antes 1'] + [f'Receita {i}' for i in range(1, 6)])
        )  # no "(2)"
        # Sending the whole wave once more reuses every document already there.
        before = self.drive.calls.count('create')
        self.run_wave(self.docs(5))
        self.assertEqual(self.drive.calls.count('create'), before)

    def test_an_unrelated_file_with_the_same_name_is_never_touched(self):
        self.run_wave(self.docs(1, 'Outra'))  # makes the folders
        day = self.day_folder()
        hers = self.drive.add('Bolo', day)  # made by her on the Drive website
        rows = self.docs(1, 'Bolo')
        Path(rows[0]['file']).rename(self.home / 'Bolo.docx')
        rows[0]['file'] = str(self.home / 'Bolo.docx')
        host = self.run_wave(rows)
        self.assertEqual(host.emitted[-1][1]['error_kind'], 'drive_conflict')
        self.assertNotIn('trashed', self.drive.store[hers])
        self.assertEqual([f['name'] for f in self.drive.in_folder(day)].count('Bolo'), 1)

    def test_an_older_copy_of_the_same_video_goes_to_the_trash(self):
        rows = self.docs(1)
        self.run_wave(rows)
        day = self.day_folder()
        old = next(f['id'] for f in self.drive.in_folder(day))
        Path(rows[0]['file']).write_bytes(b'documento feito de novo')
        self.run_wave(rows)
        self.assertTrue(self.drive.store[old].get('trashed'))  # in Drive's trash: can be restored
        self.assertEqual([f['name'] for f in self.drive.in_folder(day)], ['Receita 1'])

    def test_two_documents_with_one_name_in_the_same_wave(self):
        rows = self.docs(2)
        (self.home / 'b').mkdir()
        twin = self.home / 'b' / 'Receita 1.docx'
        twin.write_bytes(b'outra receita com o mesmo nome')
        rows[1]['file'] = str(twin)
        host = self.run_wave(rows)
        kinds = sorted(r['error_kind'] for _, r in host.emitted)
        self.assertEqual(kinds, ['', 'drive_conflict'])
        self.assertEqual(len(self.drive.in_folder(self.day_folder())), 1)

    def test_pause_lets_the_ones_on_their_way_finish(self):
        rows = self.docs(6)
        host = Host(self.token)
        self.drive.delay = 0.03
        original = d.DirectWave.send

        def send(wave, path, recipe_id, drive=None):
            host.stop.set()  # Pausar while the first ones are going
            return original(wave, path, recipe_id, drive)

        with patch.object(d.DirectWave, 'send', send):
            self.run_wave(rows, host)
        sent = [r for _, r in host.emitted if r['status'] == 'uploaded']
        self.assertGreaterEqual(len(sent), 1)
        self.assertLess(len(sent), 6)
        self.assertEqual(len(host.emitted), len(sent))  # the others stay ready, with no error

    def test_folders_failing_is_explained_once(self):
        self.drive.fail['list'] = [1, ServiceError('drive_not_connected', detail='status 401')]
        host = self.run_wave(self.docs(3))
        self.assertEqual(host.notices, ['drive_not_connected'])
        self.assertTrue(all(r['error_kind'] == 'drive_not_connected' for _, r in host.emitted))

    def test_helper_connections_are_closed(self):
        self.run_wave(self.docs(6))
        self.assertGreaterEqual(self.drive.closed, 2)  # the helpers' and the main one

    def test_one_document_alone_still_works(self):
        path = self.docs(1)[0]['file']
        link = d.upload_drive(Path(path), dict(SETTINGS), ISO, self.token, 'video000000', drive=self.drive)
        self.assertTrue(link.startswith('https://drive.google.com/'))
        again = d.upload_drive(Path(path), dict(SETTINGS), ISO, self.token, 'video000000', drive=self.drive)
        self.assertEqual(link, again)


if __name__ == '__main__':
    unittest.main()
