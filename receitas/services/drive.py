"""Google Drive: copy into the Google Drive for desktop folder (main way) or upload via the API.

The main way needs no Google sign-in in this program: Google Drive for desktop already syncs a
folder on the computer, so the program only copies the documents there. The folder is found
automatically when possible ("Meu Drive" on a G: drive on Windows, CloudStorage on a Mac).
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import random
import re
import shutil
import string
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path, PurePath
from typing import Any, TypeVar
from urllib.parse import quote_plus

from receitas.services.http import ServiceError
from receitas.storage.files import atomic_json, atomic_text, day_name, publish_file, while_held

DRIVE_ROOTS = ('Meu Drive', 'My Drive')


RECEITAS = 'Receitas'
T = TypeVar('T')


def detect_sync_folders(
    system: str | None = None,
    home: str | Path | None = None,
    drive_letters: str | None = None,
    exists: Callable[[Path], bool] = os.path.isdir,
) -> list[Path]:
    """Where Google Drive for desktop keeps "Meu Drive" on this computer (most likely first)."""
    system = system or sys.platform
    base = Path(home or Path.home())
    found: list[Path] = []
    if system.startswith('win'):
        for letter in drive_letters if drive_letters is not None else string.ascii_uppercase[2:]:
            for name in DRIVE_ROOTS:
                candidate = Path(f'{letter}:\\') / name
                if exists(candidate):
                    found.append(candidate)
        for name in ('Google Drive', *DRIVE_ROOTS):
            candidate = base / name  # older "Backup and Sync" and mirrored setups
            if exists(candidate):
                found.append(candidate)
    elif system == 'darwin':
        cloud = base / 'Library' / 'CloudStorage'
        try:
            accounts = sorted(p for p in cloud.iterdir() if p.name.startswith('GoogleDrive'))
        except OSError:
            accounts = []
        for account in accounts:
            for name in DRIVE_ROOTS:
                if exists(account / name):
                    found.append(account / name)
        if exists(base / 'Google Drive'):
            found.append(base / 'Google Drive')
    return list(dict.fromkeys(found))


def inside_drive_folder(path: str | PurePath, roots: list[Path] | None = None) -> bool:
    """True when ``path`` is inside the Google Drive for desktop folder (it syncs by itself)."""
    if not str(path).strip():
        return False
    parts = PurePath(path).parts
    if any(part in DRIVE_ROOTS or part in ('Google Drive', 'GoogleDrive') for part in parts):
        return True
    try:
        here = Path(path).expanduser().resolve()
    except OSError:
        return False
    for root in roots if roots is not None else detect_sync_folders():
        try:
            if here == root.resolve() or root.resolve() in here.parents:
                return True
        except OSError:
            continue
    return False


def local_documents_folder(home: str | PurePath | None = None) -> Path:
    """Where Direct mode keeps the documents on this computer when the chosen folder is inside Google
    Drive: "Receitas" in her Documentos folder (or her personal folder)."""
    base = Path.home()
    for name in ('Documents', 'Documentos'):
        if (base / name).is_dir() and not inside_drive_folder(base / name, []):
            return base / name / RECEITAS
    return base / RECEITAS


def documents_root(settings: dict[str, Any], roots: list[Path] | None = None) -> Path:
    """The folder new documents are saved in on this computer.

    The folder she chose, except in Direct mode (sent over the internet) when that folder is inside
    the Google Drive for desktop folder: Drive would then also sync its own copy, so the same recipe
    would appear twice (and a new one would come back as "Receita (2)"). There the documents stay
    in a folder of this computer only, and reach Drive just once, through the internet.
    """
    chosen = Path(str(settings.get('output') or Path.home() / RECEITAS)).expanduser()
    if settings.get('drive_mode') == 'api' and inside_drive_folder(chosen, roots):
        return local_documents_folder()
    return chosen


def suggested_folder(drive_root: str | PurePath) -> Path:
    """The folder documents go to inside "Meu Drive": a "Receitas" folder of their own."""
    return Path(drive_root) / RECEITAS


def describe_folder(path: str | PurePath) -> str:
    """Short, friendly name for the status line, e.g. "Meu Drive › Receitas"."""
    parts = Path(path).parts
    for i, part in enumerate(parts):
        if part in DRIVE_ROOTS or part == 'Google Drive':
            return ' › '.join(parts[i:])
    return str(path)


def test_sync(root: str | Path) -> str:
    """ "Testar envio": write, read back and remove a small file in the chosen folder."""
    folder = Path(root) if root else None
    if folder is None or not (folder.is_dir() or folder.parent.is_dir()):
        raise ServiceError('drive_folder', detail='sync folder missing')
    try:
        folder.mkdir(exist_ok=True)
        probe = folder / '.esquematizador-teste.txt'
        probe.write_text('Teste do Esquematizador de Receitas. Pode apagar.', encoding='utf-8')
        ok = probe.read_text(encoding='utf-8').startswith('Teste')
        probe.unlink()
    except OSError:
        raise ServiceError('drive_folder', detail='sync folder not writable') from None
    if not ok:
        raise ServiceError('drive_folder', detail='sync test read back failed')
    return describe_folder(folder)


def sync_local(path: Path, root: Path, iso: str, sleep: Callable[..., Any] = time.sleep) -> str:
    """Copy a document into the Google Drive for desktop folder (day folder inside); returns where."""
    if root and not Path(root).is_dir() and Path(root).parent.is_dir() and Path(root).name == RECEITAS:
        Path(root).mkdir(exist_ok=True)  # the "Receitas" folder inside Meu Drive is ours to create
    # Google Drive for desktop sometimes holds a file for a moment while it uploads it.
    return while_held(lambda: _sync_local(path, root, iso), tries=3, wait=0.6, sleep=sleep)


def _sync_local(path: Path, root: Path, iso: str) -> str:
    if not root or not Path(root).is_dir():
        raise ServiceError('drive_folder', detail='sync folder missing')
    src = Path(path)
    dest = Path(root) / day_name(iso) / src.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() == dest.resolve():
        return str(dest)
    if dest.exists():
        if src.read_bytes() == dest.read_bytes():
            return str(dest)
        raise ServiceError('drive_conflict', detail='different file with same name (sync)')
    fd, tmp = tempfile.mkstemp(prefix='.receitas-', suffix='.tmp', dir=dest.parent)
    try:
        with os.fdopen(fd, 'wb') as out, src.open('rb') as inp:
            shutil.copyfileobj(inp, out)
            out.flush()
            os.fsync(out.fileno())
        try:
            publish_file(tmp, dest)
        except FileExistsError:
            raise ServiceError('drive_conflict', detail='destination appeared during copy') from None
    finally:
        Path(tmp).unlink(missing_ok=True)
    return str(dest)


SCOPE = ['https://www.googleapis.com/auth/drive.file']
FOLDER = 'application/vnd.google-apps.folder'
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def api_error(exc: Exception) -> ServiceError:
    """A Google API failure as a plain ServiceError (with the right explanation)."""
    if isinstance(exc, ServiceError):
        return exc
    name = type(exc).__name__
    if name == 'RefreshError' and getattr(exc, 'retryable', False):
        return ServiceError('service_down', detail='permission renewal: Google is busy')
    if name in ('RefreshError', 'InvalidGrantError'):
        return ServiceError('drive_not_connected', detail='permission expired')
    status = getattr(getattr(exc, 'resp', None), 'status', None)
    if status is not None:
        text = str(getattr(exc, 'content', b'') or b'')
        status = int(status)
        if status == 401:
            return ServiceError('drive_not_connected', detail='status 401')
        if status == 403 and 'storageQuotaExceeded' in text:
            return ServiceError('drive_full', detail='storage quota exceeded')
        if status == 404:
            return ServiceError('drive_folder', detail='status 404')
        if status == 429 or (status == 403 and 'ratelimit' in text.lower()):
            return ServiceError('busy', detail=f'drive status {status}')
        if status >= 500:
            return ServiceError('service_down', detail=f'drive status {status}')
        return ServiceError('drive_failed', detail=f'drive status {status}')
    # A connection cut half-way arrives under many names (Google's client, httplib2, the system).
    if (
        name in ('TransportError', 'ServerNotFoundError', 'timeout')
        or type(exc).__module__.partition('.')[0] == 'httplib2'
        or isinstance(exc, (OSError, http.client.HTTPException))
    ):
        return ServiceError('offline', detail=f'drive: {name}')
    return ServiceError('drive_failed', detail=f'drive: {name}')


#: How many times one request is tried, and the wait (seconds) before the second try; each wait is
#: twice the one before, plus a little chance so the helpers don't all come back together.
TRIES = 4
FIRST_WAIT = 0.8
LONGEST_WAIT = 20.0
PASSING = frozenset({'offline', 'service_down', 'busy'})  # worth trying again on its own


def patiently(
    action: Callable[[], T],
    again: Callable[[], T | None] | None = None,
    reset: Callable[[], object] | None = None,
    new_folder: bool = False,
    sleep: Callable[[float], None] | None = None,
) -> T:
    """``action()``, tried again by itself when the problem is a passing one.

    A connection that went stale, a hiccup of the internet or a "busy, wait a moment" from Google
    is over in a second or two: the document simply takes a little longer, with no error shown.

    * ``again`` runs before a repeated try: when Google did the job but the answer got lost, it
      finds the result, so nothing is ever created twice;
    * ``reset`` drops the connection that just failed;
    * ``new_folder``: Google may need a moment to see a folder it has just created ("not found").
    """
    pause = sleep or time.sleep
    for attempt in range(TRIES):
        try:
            if attempt and again is not None:
                done = again()
                if done is not None:
                    return done
            return action()
        except Exception as exc:
            error = api_error(exc)
            passing = error.kind in PASSING or (new_folder and error.kind == 'drive_folder')
            if not passing or attempt == TRIES - 1:
                raise error from exc
            if reset is not None:
                try:
                    reset()
                except Exception:
                    pass  # only tidying up: the next try opens a new connection anyway
            pause(max(asked_wait(exc), FIRST_WAIT * 2**attempt + random.uniform(0, 0.4)))
    raise AssertionError('not reached: the last try returns or raises')


def asked_wait(exc: Exception) -> float:
    """The wait Google asked for (``Retry-After``), in seconds; 0 when it didn't ask."""
    resp = getattr(exc, 'resp', None)
    try:
        return min(max(float(resp.get('retry-after', 0)), 0.0), LONGEST_WAIT) if resp is not None else 0.0
    except (AttributeError, TypeError, ValueError):
        return 0.0


class Permission:
    """The Google permission every connection of a wave shares; it lasts about an hour.

    It is renewed by one thread at a time: the others wait and use the new one, so several documents
    going up together never ask Google to renew it at the same moment. It stands in for Google's own
    credentials object in each connection (``before_request`` and ``refresh`` are what that uses)."""

    def __init__(self, creds: Any, token: Path) -> None:
        self.creds = creds
        self.token = token
        self.lock = threading.Lock()
        self.used = threading.local()  # what this thread's last request was sent with

    def _renew(self) -> None:
        from functools import partial

        from google.auth.transport.requests import Request

        # A new connection each time: the last one may be from an hour ago.
        patiently(lambda: self.creds.refresh(partial(Request(), timeout=30)))
        try:
            atomic_text(self.token, self.creds.to_json())
        except OSError:
            pass  # it still works for these documents; the next time renews it again

    def ready(self) -> None:
        """Renew the permission now when it is over (or about to be)."""
        with self.lock:
            if not self.creds.valid:
                self._renew()

    def before_request(self, request: Any, method: str, url: str, headers: dict[str, str]) -> None:
        """Google's client asks for the permission before every request."""
        with self.lock:
            if not self.creds.valid:
                self._renew()
            self.creds.apply(headers)
            self.used.token = self.creds.token

    def refresh(self, request: Any) -> None:
        """Google refused the permission: renew it, unless another thread has just done that."""
        with self.lock:
            if self.creds.token == getattr(self.used, 'token', None):
                self._renew()

    def client(self) -> Any:
        """A new Google Drive connection (one per thread: Google's client can't be shared)."""
        from google_auth_httplib2 import AuthorizedHttp
        from googleapiclient.discovery import build
        from googleapiclient.http import build_http

        return build('drive', 'v3', http=AuthorizedHttp(self, http=build_http()), cache_discovery=False)


def sign_in(
    settings: dict[str, Any], token_path: str | Path, interactive: bool = False, renew: bool = False
) -> Permission:
    """Her Google permission, ready to use; with ``interactive`` the browser opens when needed.

    ``renew`` (with ``interactive``) signs in again even when the saved permission looks valid:
    "Reconectar Google Drive agora" after Google refused it. The saved permission is replaced
    only once the new one arrives."""
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow

        token = Path(token_path)
        if token.exists() and not renew:
            try:
                creds = while_held(lambda: Credentials.from_authorized_user_file(str(token), SCOPE))
                if creds.valid or creds.refresh_token:
                    permission = Permission(creds, token)
                    permission.ready()
                    return permission
            except Exception as exc:
                if not interactive:
                    # The internet failing for a moment is not a lost permission: say which it was.
                    error = exc if isinstance(exc, ServiceError) else None
                    if error is not None and error.kind in PASSING:
                        raise error from None
                    raise ServiceError('drive_not_connected', detail='token refresh failed') from None
        if not interactive:
            raise ServiceError('drive_not_connected', detail='no token')
        if not Path(settings['oauth_file']).is_file():
            raise ServiceError(
                'drive_not_connected',
                detail='authorization file missing',
                message='Escolha o arquivo de autorização do Google em Configurações → Google Drive.',
            )
        creds = InstalledAppFlow.from_client_secrets_file(settings['oauth_file'], SCOPE).run_local_server(
            port=0, timeout_seconds=180
        )
        atomic_text(token, creds.to_json())
        return Permission(creds, token)
    except ServiceError:
        raise
    except Exception as exc:
        error = api_error(exc)
        if error.kind == 'drive_failed':
            error = ServiceError('drive_not_connected', detail='authorization flow failed')
        raise error from None


def connect_drive(
    settings: dict[str, Any], token_path: str | Path, interactive: bool = False, renew: bool = False
) -> Any:
    """One Google Drive connection (see ``sign_in``)."""
    return sign_in(settings, token_path, interactive, renew).client()


def ask(request: Any, again: Callable[[], Any] | None = None, new_folder: bool = False) -> Any:
    """Send one request to Google Drive and return the answer (see ``patiently``)."""
    http_client = getattr(request, 'http', None)
    return patiently(request.execute, again, getattr(http_client, 'close', None), new_folder)


def quote(s: str) -> str:
    """Escape a value for a Drive search query."""
    return s.replace('\\', '\\\\').replace("'", "\\'")


def lookup(drive: Any, q: str, fields: str = 'id,name,mimeType,webViewLink') -> list[Any]:
    """Every Drive file matching a search query (all result pages)."""
    out = []
    page = None
    while True:
        res = ask(
            drive.files().list(
                q=q + ' and trashed = false',
                fields=f'nextPageToken, files({fields})',
                pageToken=page,
                pageSize=100,
            ),
            new_folder=True,  # looking inside a folder made a moment ago
        )
        out += res.get('files', [])
        page = res.get('nextPageToken')
        if not page:
            return out


def folder(drive: Any, parent: str, name: str, marker: str) -> str:
    """The id of a folder inside ``parent``, created when missing (marked so it is found again)."""
    q = f"'{quote(parent)}' in parents and mimeType = '{FOLDER}' and name = '{quote(name)}'"

    def existing() -> dict[str, Any] | None:
        found = lookup(drive, q)
        if len(found) > 1:
            raise ServiceError(
                'drive_conflict',
                detail='duplicate folders',
                message='Há duas pastas com o mesmo nome no seu Drive. Apague ou renomeie uma delas.',
            )
        return found[0] if found else None

    made = existing() or ask(
        drive.files().create(
            body={
                'name': name,
                'mimeType': FOLDER,
                'parents': [parent],
                'appProperties': {'receitas': marker},
            },
            fields='id',
        ),
        again=existing,  # made, but the answer got lost: use that one, never a second folder
        new_folder=True,
    )
    return str(made['id'])


def target_folder(drive: Any, settings: dict[str, Any]) -> str:
    """The Drive folder documents go to.

    The app may only see folders it created itself (the "drive.file" permission), so a folder
    made on the Drive website can't be used; it uses (or creates) a folder with the chosen name.
    An older link setting is still tried first and quietly replaced if it can't be reached.
    """
    parent = settings.get('drive_parent', '').strip()
    if '/folders/' in parent:
        parent = parent.split('/folders/', 1)[1].split('?', 1)[0].split('/', 1)[0]
    if parent:
        try:
            info = ask(drive.files().get(fileId=parent, fields='id,mimeType,trashed'))
            if info.get('mimeType') == FOLDER and not info.get('trashed'):
                return parent
        except Exception as exc:
            if api_error(exc).kind not in ('drive_folder', 'drive_failed'):
                raise
    name = (settings.get('drive_folder_name') or RECEITAS).strip() or RECEITAS
    return folder(drive, 'root', name, 'root')


def test_api(settings: dict[str, Any], token_path: str | Path, drive: Any = None) -> str:
    """ "Testar envio" for the advanced mode: reach the folder and create/remove a small file."""
    try:
        drive = drive if drive is not None else connect_drive(settings, token_path)
        parent = target_folder(drive, settings)
        made = ask(
            drive.files().create(body={'name': '.esquematizador-teste', 'parents': [parent]}, fields='id'),
            new_folder=True,
        )
        ask(drive.files().delete(fileId=made['id']))
        return (settings.get('drive_folder_name') or RECEITAS).strip() or RECEITAS
    except Exception as exc:
        raise api_error(exc) from None


def upload_drive(
    path: Path, settings: dict[str, Any], iso: str, token_path: str | Path, recipe_id: str, drive: Any = None
) -> str:
    """Upload one document to the day's folder on Google Drive; returns its web link.

    A wave of several documents uses :class:`DirectWave` instead (folders found once, sent in parallel)."""
    try:
        drive = drive if drive is not None else connect_drive(settings, token_path)
        wave = DirectWave(settings, iso, Path(token_path).parent, lambda: drive)
        wave.prepare(drive)
        return wave.send(path, recipe_id, drive)
    except Exception as exc:
        raise api_error(exc) from None


def read_document(path: Path) -> bytes:
    """A document's contents, in one reading. A brand-new one may still be held for a moment by the
    antivirus (Windows): that is waited for, up to about four seconds."""
    try:
        return while_held(lambda: path.read_bytes(), tries=5, wait=0.25)
    except FileNotFoundError:
        raise ServiceError('file_missing') from None
    except OSError as exc:
        raise ServiceError('drive_failed', detail=f'reading the document: {type(exc).__name__}') from None


def _link(found: dict[str, Any]) -> str:
    return found.get('webViewLink') or 'https://drive.google.com/open?id=' + found['id']


#: Documents sent at the same time in Direct mode: quick, and still polite to Google.
PARALLEL_UPLOADS = 3


class DirectWave:
    """One Direct-mode wave of documents (3.23): what used to be asked again for every file is
    asked once, and the files go up a few at a time.

    * the main folder and the day's folder are found (or created) once per wave;
    * the day's folder is listed once, so a document already sent, or a name already used, is
      known without a search per file;
    * each sending thread has its own Drive connection (``connect``): Google's client can't be
      shared between threads (the permission behind them is one and the same: ``Permission``);
    * a passing problem (internet, Google busy, a folder made a second ago) is tried again by
      itself, file by file, before anything is called a failure (``patiently``);
    * ``(2)`` never happens: an identical document already there is simply reused; an older copy
      of the *same video* sent by this program (``receitaVideo``) is put in Drive's trash (it can
      be restored for 30 days) once the new one is up; a file with that name that is anything
      else is never touched, and that document is reported instead.
    """

    def __init__(self, settings: dict[str, Any], iso: str, home: Path, connect: Callable[[], Any]) -> None:
        self.settings = settings
        self.iso = iso
        self.home = Path(home)
        self.connect = connect
        self.daily = ''
        self.lock = threading.Lock()
        self.by_marker: dict[str, dict[str, Any]] = {}
        self.by_name: dict[str, dict[str, Any]] = {}
        self.older: dict[tuple[str, str], list[dict[str, Any]]] = {}  # (video, name): copies there now
        self.taken: set[str] = set()  # names being sent right now by another thread
        self.local = threading.local()
        self.opened: list[Any] = []  # the helpers' own connections, closed with ``close``

    def client(self) -> Any:
        """This thread's own Drive connection."""
        drive = getattr(self.local, 'drive', None)
        if drive is None:
            drive = self.local.drive = self.connect()
            with self.lock:
                self.opened.append(drive)
        return drive

    def close(self) -> None:
        """Close the connections the helpers opened (never the one given to ``prepare``)."""
        for drive in self.opened:
            try:
                drive.close()
            except Exception:
                pass  # closing is tidying up only
        self.opened.clear()

    def prepare(self, drive: Any) -> None:
        """Find the folders and list what the day's folder already holds (once per wave)."""
        self.local.drive = drive
        parent = target_folder(drive, self.settings)
        self.daily = folder(drive, parent, day_name(self.iso), self.iso)
        remember_folders(self.home, parent, self.iso, self.daily)
        for found in lookup(drive, f"'{quote(self.daily)}' in parents", 'id,name,webViewLink,appProperties'):
            props = found.get('appProperties') or {}
            if props.get('receitaExport'):
                self.by_marker[props['receitaExport']] = found
            name = found.get('name', '')
            if props.get('receitaVideo'):
                self.older.setdefault((props['receitaVideo'], name), []).append(found)
            self.by_name.setdefault(name, found)

    def name_for(self, src: Path) -> str:
        """The document's name in Drive (without ".docx" when Drive turns it into a Google Doc)."""
        return src.stem if self.settings['drive_convert'] else src.name

    def send(self, path: Path | str, recipe_id: str, drive: Any = None) -> str:
        """Send one document; returns its web link. Raises ServiceError."""
        try:
            return self._send(Path(path), recipe_id, drive if drive is not None else self.client())
        except Exception as exc:
            raise api_error(exc) from None

    def _send(self, src: Path, recipe_id: str, drive: Any) -> str:
        from googleapiclient.http import MediaInMemoryUpload

        data = read_document(src)  # once: what is sent is exactly what the marker describes
        marker = hashlib.sha256(
            (recipe_id + '|' + self.iso + '|' + src.name + '|' + hashlib.sha256(data).hexdigest()).encode()
        ).hexdigest()
        name = self.name_for(src)
        with self.lock:
            there = self.by_marker.get(marker)
            same = self.by_name.get(name)
            mine = same is not None and (same.get('appProperties') or {}).get('receitaVideo') == recipe_id
            if there is None and ((same is not None and not mine) or name in self.taken):
                raise ServiceError('drive_conflict', detail='same name in Drive folder')
            if there is None:
                self.taken.add(name)
        if there is not None:  # this very document is already there
            self.tidy(drive, recipe_id, name, there['id'])
            return _link(there)
        try:
            body: dict[str, Any] = {
                'name': name,
                'parents': [self.daily],
                'appProperties': {'receitaExport': marker, 'receitaVideo': recipe_id},
            }
            if self.settings['drive_convert']:
                body['mimeType'] = 'application/vnd.google-apps.document'

            def arrived() -> dict[str, Any] | None:
                """Sent, but the answer got lost on the way: that copy is the one."""
                q = (
                    f"'{quote(self.daily)}' in parents and "
                    f"appProperties has {{ key='receitaExport' and value='{marker}' }}"
                )
                found = lookup(drive, q, 'id,name,webViewLink')
                return found[0] if found else None

            made = ask(
                drive.files().create(
                    body=body,
                    media_body=MediaInMemoryUpload(data, mimetype=DOCX, resumable=False),
                    fields='id,webViewLink',
                ),
                again=arrived,
                new_folder=True,  # the day's folder may be one second old
            )
            made = dict(made, name=name, appProperties=body['appProperties'])
            with self.lock:
                self.by_marker[marker] = made
                self.by_name[name] = made
            self.tidy(drive, recipe_id, name, made['id'])
            return _link(made)
        finally:
            with self.lock:
                self.taken.discard(name)

    def tidy(self, drive: Any, recipe_id: str, name: str, keep: str) -> None:
        """Older copies of this same video go to Drive's trash, never deleted for good.

        The new document is already safe in Drive, so a problem here is never "not sent": the older
        copy just stays until this recipe is sent again."""
        with self.lock:
            copies = self.older.pop((recipe_id, name), [])
        for old in copies:
            if old['id'] == keep:
                continue
            try:
                ask(drive.files().update(fileId=old['id'], body={'trashed': True}))
            except ServiceError:
                pass


FOLDERS_FILE = 'drive-pastas.json'


def remember_folders(home: Path, root_id: str, iso: str, day_id: str) -> None:
    """Keep the Drive folder ids (only ids, nothing personal) so "Abrir pasta das receitas" can open them."""
    path = Path(home) / FOLDERS_FILE
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        days = data.get('days', {}) if isinstance(data, dict) else {}
    except (OSError, ValueError):
        days = {}
    days[iso] = day_id
    days = dict(sorted(days.items())[-400:])
    try:
        atomic_json(path, {'root': root_id, 'days': days})
    except OSError:
        pass


def folder_url(folder_id: str) -> str:
    """The web address of a Drive folder."""
    return f'https://drive.google.com/drive/folders/{folder_id}'


def recipes_location(settings: dict[str, Any], home: Path, iso: str) -> tuple[Any, ...]:
    """Where "Abrir pasta das receitas" goes: ``(web_url or None, local_folder)``.

    * Envio direto (api): the day's Drive folder (or the main one), opened on drive.google.com.
    * Google Drive para computador (sync): Drive on the web, searching for the folder (Drive for
      desktop doesn't tell other programs the web address); the synced folder is the fallback.
    * Só no computador: the day's folder in the documents folder.
    """
    local = documents_root(settings) / day_name(iso)
    mode = settings.get('drive_mode', 'off')
    if mode == 'api':
        try:
            data = json.loads((Path(home) / FOLDERS_FILE).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        found = data.get('days')
        days = found if isinstance(found, dict) else {}
        target = days.get(iso) or data.get('root')
        if isinstance(target, str) and re.fullmatch(r'[\w-]{10,}', target):
            return folder_url(target), local
        return None, local
    if mode == 'sync' and settings.get('sync_path', '').strip():
        synced = Path(settings['sync_path']).expanduser()
        day = synced / day_name(iso)
        name = synced.name or RECEITAS
        return 'https://drive.google.com/drive/search?q=' + quote_plus(f'title:"{name}"'), (
            day if day.is_dir() else synced
        )
    return None, local


def drive_reachable(timeout: float = 2.5) -> bool:
    """True when Google Drive answers on the internet right now (a quick check, no sign-in)."""
    import socket

    try:
        with socket.create_connection(('drive.google.com', 443), timeout=timeout):
            return True
    except OSError:
        return False
