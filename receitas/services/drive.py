"""Google Drive: copy into the Google Drive for desktop folder (main way) or upload via the API.

The main way needs no Google sign-in in this program: Google Drive for desktop already syncs a
folder on the computer, so the program only copies the documents there. The folder is found
automatically when possible ("Meu Drive" on a G: drive on Windows, CloudStorage on a Mac).
"""

from __future__ import annotations

import hashlib
import json
import os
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
from receitas.storage.files import atomic_json, atomic_text, day_name, publish_file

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


def _with_retries(
    action: Callable[[], T], attempts: int = 3, wait: float = 0.6, sleep: Callable[[float], None] = time.sleep
) -> T:
    """Google Drive for desktop sometimes holds a file for a moment while it uploads it."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            sleep(wait * (2**attempt))
    raise AssertionError('not reached: the last attempt returns or raises')


def sync_local(path: Path, root: Path, iso: str, sleep: Callable[..., Any] = time.sleep) -> str:
    """Copy a document into the Google Drive for desktop folder (day folder inside); returns where."""
    if root and not Path(root).is_dir() and Path(root).parent.is_dir() and Path(root).name == RECEITAS:
        Path(root).mkdir(exist_ok=True)  # the "Receitas" folder inside Meu Drive is ours to create
    return _with_retries(lambda: _sync_local(path, root, iso), sleep=sleep)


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
    if name in (
        'TransportError',
        'ServerNotFoundError',
        'ConnectionError',
        'timeout',
        'TimeoutError',
    ) or isinstance(exc, OSError):
        return ServiceError('offline', detail=f'drive: {name}')
    return ServiceError('drive_failed', detail=f'drive: {name}')


RETRIES = 3


def connect_drive(
    settings: dict[str, Any], token_path: str | Path, interactive: bool = False, renew: bool = False
) -> Any:
    """A Google Drive client; with ``interactive`` the browser opens to sign in when needed.

    ``renew`` (with ``interactive``) signs in again even when the saved permission looks valid:
    "Reconectar Google Drive agora" after Google refused it. The saved permission is replaced
    only once the new one arrives."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        token = Path(token_path)
        creds = None
        if token.exists() and not renew:
            try:
                creds = Credentials.from_authorized_user_file(str(token), SCOPE)
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
            except Exception:
                if not interactive:
                    raise ServiceError('drive_not_connected', detail='token refresh failed') from None
                creds = None
        if not creds or not creds.valid:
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
        fresh = creds.to_json()
        try:
            unchanged = token.exists() and token.read_text(encoding='utf-8') == fresh
        except OSError:
            unchanged = False
        if not unchanged:
            atomic_text(token, fresh)  # only when the permission was renewed or created
        return build('drive', 'v3', credentials=creds, cache_discovery=False)
    except ServiceError:
        raise
    except Exception as exc:
        error = api_error(exc)
        if error.kind == 'drive_failed':
            error = ServiceError('drive_not_connected', detail='authorization flow failed')
        raise error from None


def quote(s: str) -> str:
    """Escape a value for a Drive search query."""
    return s.replace('\\', '\\\\').replace("'", "\\'")


def lookup(drive: Any, q: str, fields: str = 'id,name,mimeType,webViewLink') -> list[Any]:
    """Every Drive file matching a search query (all result pages)."""
    out = []
    page = None
    while True:
        res = (
            drive.files()
            .list(
                q=q + ' and trashed = false',
                fields=f'nextPageToken, files({fields})',
                pageToken=page,
                pageSize=100,
            )
            .execute(num_retries=RETRIES)
        )
        out += res.get('files', [])
        page = res.get('nextPageToken')
        if not page:
            return out


def folder(drive: Any, parent: str, name: str, marker: str) -> str:
    """The id of a folder inside ``parent``, created when missing (marked so it is found again)."""
    q = f"'{quote(parent)}' in parents and mimeType = '{FOLDER}' and name = '{quote(name)}'"
    existing = lookup(drive, q)
    if len(existing) > 1:
        raise ServiceError(
            'drive_conflict',
            detail='duplicate folders',
            message='Há duas pastas com o mesmo nome no seu Drive. Apague ou renomeie uma delas.',
        )
    if existing:
        return existing[0]['id']
    return (
        drive.files()
        .create(
            body={
                'name': name,
                'mimeType': FOLDER,
                'parents': [parent],
                'appProperties': {'receitas': marker},
            },
            fields='id',
        )
        .execute(num_retries=RETRIES)['id']
    )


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
            info = drive.files().get(fileId=parent, fields='id,mimeType,trashed').execute(num_retries=RETRIES)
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
        made = (
            drive.files()
            .create(body={'name': '.esquematizador-teste', 'parents': [parent]}, fields='id')
            .execute(num_retries=RETRIES)
        )
        drive.files().delete(fileId=made['id']).execute(num_retries=RETRIES)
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
      shared between threads;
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
            self.by_name.setdefault(found.get('name', ''), found)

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
        from googleapiclient.http import MediaFileUpload

        data = src.read_bytes()
        marker = hashlib.sha256(
            (recipe_id + '|' + self.iso + '|' + src.name + '|' + hashlib.sha256(data).hexdigest()).encode()
        ).hexdigest()
        name = self.name_for(src)
        with self.lock:
            if marker in self.by_marker:
                return _link(self.by_marker[marker])  # this very document is already there
            same = self.by_name.get(name)
            mine = same is not None and (same.get('appProperties') or {}).get('receitaVideo') == recipe_id
            if (same is not None and not mine) or name in self.taken:
                raise ServiceError('drive_conflict', detail='same name in Drive folder')
            self.taken.add(name)
        try:
            body: dict[str, Any] = {
                'name': name,
                'parents': [self.daily],
                'appProperties': {'receitaExport': marker, 'receitaVideo': recipe_id},
            }
            if self.settings['drive_convert']:
                body['mimeType'] = 'application/vnd.google-apps.document'
            made = (
                drive.files()
                .create(
                    body=body,
                    media_body=MediaFileUpload(str(src), mimetype=DOCX, resumable=False),
                    fields='id,webViewLink',
                )
                .execute(num_retries=RETRIES)
            )
            if mine and same is not None:
                # The older copy of this same video goes to Drive's trash, never deleted for good.
                drive.files().update(fileId=same['id'], body={'trashed': True}).execute(num_retries=RETRIES)
            made = dict(made, name=name, appProperties=body['appProperties'])
            with self.lock:
                self.by_marker[marker] = made
                self.by_name[name] = made
            return _link(made)
        finally:
            with self.lock:
                self.taken.discard(name)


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
