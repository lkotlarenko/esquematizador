"""3.25: a document made a moment ago reaches Google Drive on the first try.

These run Google's own client library against a pretend network (``Net``), so the permission, the
connections and the repeated tries are the real ones; only the internet is invented."""

from __future__ import annotations

import http.client
import json
import re
import ssl
import tempfile
import threading
import time
import unittest
from datetime import UTC, datetime, timedelta
from email.parser import BytesParser
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httplib2

from receitas.services import drive as d
from receitas.services.http import ServiceError
from receitas.storage import files
from tests.test_drive_wave import ISO, SETTINGS, Host

FOLDER = d.FOLDER


def when(minutes: float) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')


class Net:
    """Google's side: gives out permissions and keeps files; ``trouble`` breaks chosen requests."""

    def __init__(self):
        self.lock = threading.Lock()
        self.good = 'ficha-1'
        self.renewals = 0
        self.files: dict[str, dict] = {}
        self.connections: list[Connection] = []
        self.requests: list[tuple[str, str]] = []
        self.trouble = lambda kind, n: None  # (kind, how many of that kind so far) -> what goes wrong
        self.count: dict[str, int] = {}
        self.renewal_trouble: list = []

    # --- renewing the permission (google.auth.transport.requests.Request) -------------------
    def renew(self, url, method='GET', body=None, headers=None, timeout=None, **_):
        time.sleep(0.05)  # long enough for every helper to be waiting at the door
        with self.lock:
            if self.renewal_trouble:
                raise self.renewal_trouble.pop(0)
            self.renewals += 1
            self.good = f'ficha-{self.renewals + 1}'
            answer = {'access_token': self.good, 'expires_in': 3599, 'token_type': 'Bearer'}
        return SimpleNamespace(status=200, headers={}, data=json.dumps(answer).encode())

    # --- the Drive requests ---------------------------------------------------------------
    def answer(self, uri, method, body, headers):
        kind = 'send' if '/upload/' in uri else {'GET': 'list', 'POST': 'folder', 'PATCH': 'trash'}[method]
        with self.lock:
            self.count[kind] = n = self.count.get(kind, 0) + 1
            self.requests.append((kind, headers.get('authorization', '')))
            if headers.get('authorization') != 'Bearer ' + self.good:
                return 401, {}
        trouble = self.trouble(kind, n)
        if isinstance(trouble, int):
            return trouble, {}
        if isinstance(trouble, Exception):
            raise trouble
        with self.lock:
            result = getattr(self, kind)(uri, body, headers)
        if trouble == 'answer lost':
            raise ConnectionResetError(104, 'reset after the file was kept')
        return 200, result

    def list(self, uri, body, headers):
        from urllib.parse import parse_qs, urlparse

        q = parse_qs(urlparse(uri).query)['q'][0]
        parent = re.search(r"'([^']+)' in parents", q).group(1)
        name = re.search(r"name = '([^']+)'", q)
        marker = re.search(r"value='([^']+)'", q)
        return {
            'files': [
                f
                for f in self.files.values()
                if parent in f['parents']
                and not f.get('trashed')
                and (not name or f['name'] == name.group(1))
                and (not marker or f['appProperties'].get('receitaExport') == marker.group(1))
            ]
        }

    def keep(self, meta):
        ident = f'arquivo{len(self.files):04d}'
        self.files[ident] = dict(meta, id=ident, webViewLink=f'https://drive.google.com/file/d/{ident}')
        return self.files[ident]

    def folder(self, uri, body, headers):
        return self.keep(json.loads(body))

    def send(self, uri, body, headers):
        raw = b'Content-Type: ' + headers['content-type'].encode() + b'\r\n\r\n' + body
        meta, content = BytesParser().parsebytes(raw).get_payload()
        return self.keep(
            dict(json.loads(meta.get_payload()), content=content.get_payload(decode=True).decode())
        )

    def trash(self, uri, body, headers):
        found = self.files[re.search(r'/files/([^?]+)', uri).group(1)]
        found.update(json.loads(body))
        return found

    def documents(self):
        return [f for f in self.files.values() if f.get('mimeType') != FOLDER and not f.get('trashed')]


class Connection:
    """Stands in for ``httplib2.Http``: remembers which threads used it and whether it was dropped."""

    def __init__(self, net):
        self.net, self.threads, self.closed = net, set(), 0
        net.connections.append(self)

    def request(self, uri, method='GET', body=None, headers=None, **_):
        self.threads.add(threading.get_ident())
        status, data = self.net.answer(uri, method, body, headers or {})
        return httplib2.Response({'status': status}), json.dumps(data).encode()

    def close(self):
        self.closed += 1


class FirstTry(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.token = self.home / 'drive-token.json'
        self.net = net = Net()
        self.permission(minutes=50)
        self.waits: list[float] = []
        for target in (
            patch('googleapiclient.http.build_http', lambda: Connection(net)),
            patch('google.auth.transport.requests.Request', lambda *a, **k: net.renew),
            patch.object(d, 'FIRST_WAIT', 0.01),
            patch.object(d.random, 'uniform', lambda a, b: 0.0),
        ):
            target.start()
            self.addCleanup(target.stop)

    def permission(self, minutes):
        """The saved permission: valid for ``minutes`` more (negative: already over)."""
        self.token.write_text(
            json.dumps(
                {
                    'token': 'ficha-1',
                    'refresh_token': 'renovar',
                    'client_id': 'id',
                    'client_secret': 'segredo',
                    'token_uri': 'https://oauth2.googleapis.com/token',
                    'expiry': when(minutes),
                }
            ),
            encoding='utf-8',
        )

    def docs(self, n):
        rows = []
        for i in range(n):
            path = self.home / f'Receita {i + 1}.docx'
            path.write_bytes(f'documento {i}'.encode())
            rows.append({'id': f'v{i}', 'name': path.stem, 'file': str(path), 'uploaded': '', 'note': ''})
        return rows

    def send(self, rows):
        host = Host(self.token)
        host.upload_worker(rows, dict(SETTINGS), {}, ISO)
        return host

    def all_went(self, host, n):
        self.assertEqual([r['error_detail'] for _, r in host.emitted if r['status'] != 'uploaded'], [])
        self.assertEqual(len(host.emitted), n)
        self.assertEqual(host.notices, [])
        self.assertEqual(len(self.net.documents()), n, 'every document once: none missing, none twice')

    # --- the permission -------------------------------------------------------------------------
    def test_an_expired_permission_is_renewed_exactly_once(self):
        self.permission(minutes=-10)
        self.all_went(self.send(self.docs(9)), 9)
        self.assertEqual(self.net.renewals, 1)
        self.assertEqual({used for _, used in self.net.requests}, {'Bearer ficha-2'})
        self.assertEqual(json.loads(self.token.read_text(encoding='utf-8'))['token'], 'ficha-2')

    def test_helpers_never_race_to_renew(self):
        """The permission runs out (or is refused) while three helpers are sending: one renewal."""
        for refused in (False, True):
            with self.subTest(refused=refused):
                self.permission(minutes=50)
                self.net.good, self.net.renewals = 'ficha-1', 0
                permission = d.sign_in(dict(SETTINGS), self.token)
                clients = [permission.client() for _ in range(6)]
                if refused:
                    self.net.good = 'outra'  # Google stopped accepting the one we have
                else:
                    permission.creds.expiry = datetime(2020, 1, 1)
                gate = threading.Barrier(len(clients))
                errors = []

                def work(client, gate=gate, errors=errors):
                    gate.wait()
                    try:
                        d.lookup(client, "'root' in parents")
                    except Exception as exc:
                        errors.append(exc)

                threads = [threading.Thread(target=work, args=(c,)) for c in clients]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(errors, [])
                self.assertEqual(self.net.renewals, 1)

    def test_a_hiccup_while_renewing_is_not_a_lost_permission(self):
        from google.auth.exceptions import TransportError

        self.permission(minutes=-10)
        self.net.renewal_trouble = [TransportError('reset'), TransportError('reset')]
        self.all_went(self.send(self.docs(2)), 2)

    def test_no_internet_while_renewing_says_so_and_a_refused_one_asks_to_reconnect(self):
        from google.auth.exceptions import RefreshError, TransportError

        for trouble, kind in ((TransportError('no net'), 'offline'), (RefreshError('invalid_grant'), None)):
            self.permission(minutes=-10)
            self.net.renewal_trouble = [trouble] * d.TRIES
            with self.assertRaises(ServiceError) as caught:
                d.sign_in(dict(SETTINGS), self.token)
            self.assertEqual(caught.exception.kind, kind or 'drive_not_connected')

    # --- the connections --------------------------------------------------------------------------
    def test_no_connection_is_shared_between_threads(self):
        self.net.trouble = lambda kind, n: time.sleep(0.02)
        self.all_went(self.send(self.docs(9)), 9)
        self.assertGreater(len(self.net.connections), 2)
        self.assertTrue(all(len(c.threads) <= 1 for c in self.net.connections))
        self.assertTrue(all(c.closed for c in self.net.connections))

    def test_passing_problems_are_tried_again_without_an_error(self):
        for trouble in (
            ConnectionResetError(10054, 'the connection had gone stale'),
            ssl.SSLEOFError(8, 'EOF occurred in violation of protocol'),
            TimeoutError('timed out'),
            http.client.RemoteDisconnected('closed without response'),
            http.client.IncompleteRead(b''),
            httplib2.ServerNotFoundError('no address'),
            429,
            500,
            502,
            503,
        ):
            with self.subTest(trouble=repr(trouble)):
                self.net.files.clear()
                self.net.count.clear()
                self.net.trouble = lambda kind, n, t=trouble: t if n == 1 else None  # first of each kind
                self.all_went(self.send(self.docs(3)), 3)

    def test_a_folder_made_a_second_ago_may_not_be_found_yet(self):
        self.net.trouble = lambda kind, n: 404 if kind == 'send' and n <= 3 else None
        self.all_went(self.send(self.docs(3)), 3)

    def test_an_answer_lost_on_the_way_never_makes_a_second_copy(self):
        self.net.trouble = lambda kind, n: 'answer lost' if n == 1 and kind != 'list' else None
        self.all_went(self.send(self.docs(3)), 3)
        folders = [f['name'] for f in self.net.files.values() if f.get('mimeType') == FOLDER]
        self.assertEqual(sorted(folders), sorted({d.day_name(ISO), 'Receitas'}))

    def test_a_problem_that_stays_is_still_reported(self):
        self.net.trouble = lambda kind, n: 503 if kind == 'send' else None
        host = self.send(self.docs(1))
        self.assertEqual(host.emitted[0][1]['error_kind'], 'service_down')
        self.assertEqual(self.net.count['send'], d.TRIES)

    def test_a_refusal_is_not_repeated(self):
        self.net.trouble = lambda kind, n: 400 if kind == 'send' else None
        self.assertEqual(self.send(self.docs(1)).emitted[0][1]['error_kind'], 'drive_failed')
        self.assertEqual(self.net.count['send'], 1)

    def test_the_older_copy_staying_is_not_a_failed_document(self):
        rows = self.docs(1)
        self.send(rows)
        Path(rows[0]['file']).write_bytes(b'feito de novo')
        self.net.trouble = lambda kind, n: 503 if kind == 'trash' else None
        host = self.send(rows)
        self.assertEqual(host.emitted[0][1]['status'], 'uploaded')
        self.net.trouble = lambda kind, n: None
        self.send(rows)  # sent again: nothing new goes up, and the older copy is put away
        self.assertEqual([f['content'] for f in self.net.documents()], ['feito de novo'])

    # --- the document on this computer ------------------------------------------------------------
    def test_a_document_held_by_the_antivirus_is_waited_for(self):
        rows = self.docs(3)
        held = {r['file']: 2 for r in rows}
        real = Path.read_bytes

        def read(path):
            if held.get(str(path), 0):
                held[str(path)] -= 1
                raise PermissionError(13, 'being used by another process')
            return real(path)

        with patch.object(Path, 'read_bytes', read), patch.object(files.time, 'sleep'):
            host = self.send(rows)
        self.all_went(host, 3)
        self.assertEqual(
            {f['content'] for f in self.net.documents()}, {'documento 0', 'documento 1', 'documento 2'}
        )

    def test_a_document_held_for_good_is_not_called_an_internet_problem(self):
        with patch.object(Path, 'read_bytes', side_effect=PermissionError), patch.object(files.time, 'sleep'):
            with self.assertRaises(ServiceError) as caught:
                d.read_document(self.home / 'x.docx')
        self.assertEqual(caught.exception.kind, 'drive_failed')

    def test_publishing_a_new_document_waits_for_the_antivirus_too(self):
        """Windows: giving the finished document its name is refused while it is being checked."""
        temp, dest = self.home / 'a.tmp', self.home / 'Bolo.docx'
        temp.write_bytes(b'x')
        real, calls = files.os.rename, []

        def rename(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(13, 'being used by another process')
            real(a, b)

        with patch.object(files.os, 'name', 'nt'), patch.object(files.os, 'rename', rename):
            with patch.object(files.time, 'sleep'), patch.object(files, 'Path', type(temp)):
                files.publish_file(temp, dest)
        self.assertEqual((dest.read_bytes(), len(calls)), (b'x', 3))


class Waits(unittest.TestCase):
    def test_each_wait_is_longer_and_what_google_asks_is_respected(self):
        waits = []
        error = ServiceError('busy', detail='429')

        def fail():
            raise error

        with patch.object(d.random, 'uniform', lambda a, b: b), self.assertRaises(ServiceError):
            d.patiently(fail, sleep=waits.append)
        self.assertEqual([round(w, 1) for w in waits], [1.2, 2.0, 3.6])
        asked = SimpleNamespace(resp={'retry-after': '7'})
        self.assertEqual(d.asked_wait(asked), 7.0)
        self.assertEqual(d.asked_wait(SimpleNamespace(resp={'retry-after': '9999'})), d.LONGEST_WAIT)
        self.assertEqual(d.asked_wait(ValueError()), 0.0)


if __name__ == '__main__':
    unittest.main()
