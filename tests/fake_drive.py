"""A small stand-in for Google's Drive client: enough of ``files()`` for the Direct-mode tests.

Every call can take a little time (``delay``), like a real request over the internet, so the
tests can see how many requests a wave makes and how many run at the same time.
"""

from __future__ import annotations

import itertools
import re
import threading
import time
from typing import Any


class Call:
    def __init__(self, drive: FakeDrive, kind: str, run: Any) -> None:
        self.drive, self.kind, self.run = drive, kind, run

    def execute(self, num_retries: int = 0) -> Any:
        drive = self.drive
        with drive.lock:
            drive.calls.append(self.kind)
            drive.running += 1
            drive.most = max(drive.most, drive.running)
        try:
            if drive.delay:
                time.sleep(drive.delay)
            failure = drive.fail.get(self.kind)
            if failure is not None and failure[0] > 0:
                failure[0] -= 1
                raise failure[1]
            return self.run()
        finally:
            with drive.lock:
                drive.running -= 1


class Files:
    def __init__(self, drive: FakeDrive) -> None:
        self.drive = drive

    def list(self, q: str, fields: str = '', pageToken: Any = None, pageSize: int = 100) -> Call:
        def run() -> dict[str, Any]:
            parent = re.search(r"'([^']+)' in parents", q)
            name = re.search(r"name = '([^']+)'", q)
            folder = "mimeType = 'application/vnd.google-apps.folder'" in q
            prop = re.search(r"appProperties has \{ key='(\w+)' and value='([^']+)' \}", q)
            found = [
                dict(f)
                for f in self.drive.store.values()
                if not f.get('trashed')
                and (parent is None or parent.group(1) in f['parents'])
                and (name is None or f['name'] == name.group(1))
                and (not folder or f.get('mimeType') == 'application/vnd.google-apps.folder')
                and (prop is None or (f.get('appProperties') or {}).get(prop.group(1)) == prop.group(2))
            ]
            return {'files': found}

        return Call(self.drive, 'list', run)

    def create(self, body: dict[str, Any], media_body: Any = None, fields: str = '') -> Call:
        def run() -> dict[str, Any]:
            ident = f'id{next(self.drive.ids):04d}xx'
            self.drive.store[ident] = dict(
                body, id=ident, webViewLink=f'https://drive.google.com/file/d/{ident}'
            )
            return {'id': ident, 'webViewLink': self.drive.store[ident]['webViewLink']}

        return Call(self.drive, 'create', run)

    def update(self, fileId: str, body: dict[str, Any]) -> Call:
        def run() -> dict[str, Any]:
            self.drive.store[fileId].update(body)
            return {'id': fileId}

        return Call(self.drive, 'update', run)

    def get(self, fileId: str, fields: str = '') -> Call:
        return Call(self.drive, 'get', lambda: dict(self.drive.store[fileId]))

    def delete(self, fileId: str) -> Call:
        return Call(self.drive, 'delete', lambda: self.drive.store.pop(fileId))


class FakeDrive:
    """One shared "Google Drive"; ``client()`` gives a connection to it (one per thread)."""

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay
        self.store: dict[str, dict[str, Any]] = {}
        self.calls: list[str] = []
        self.lock = threading.Lock()
        self.running = 0
        self.most = 0
        self.ids = itertools.count(1)
        self.fail: dict[str, list[Any]] = {}  # kind -> [times left, exception]
        self.closed = 0

    def files(self) -> Files:
        return Files(self)

    def client(self) -> FakeDrive:
        """Like ``services.drive.Permission.client`` (every connection reaches this same Drive)."""
        return self

    def close(self) -> None:
        self.closed += 1

    def add(self, name: str, parent: str, **extra: Any) -> str:
        ident = f'id{next(self.ids):04d}xx'
        self.store[ident] = dict(
            id=ident,
            name=name,
            parents=[parent],
            webViewLink=f'https://drive.google.com/file/d/{ident}',
            **extra,
        )
        return ident

    def in_folder(self, parent: str) -> list[dict[str, Any]]:
        return [f for f in self.store.values() if parent in f.get('parents', []) and not f.get('trashed')]
