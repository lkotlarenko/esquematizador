"""Google Drive: copy into the Google Drive for desktop folder (main way) or upload via the API.

The main way needs no Google sign-in in this program: Google Drive for desktop already syncs a
folder on the computer, so the program only copies the documents there. The folder is found
automatically when possible ("Meu Drive" on a G: drive on Windows, CloudStorage on a Mac).
"""

import hashlib
import json
import os
import re
import shutil
import string
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote_plus

from receitas.services.http import ServiceError
from receitas.storage.files import atomic_json, atomic_text, day_name, publish_file

DRIVE_ROOTS = ('Meu Drive', 'My Drive')


RECEITAS = 'Receitas'


def detect_sync_folders(system=None, home=None, drive_letters=None, exists=os.path.isdir):
    """Where Google Drive for desktop keeps "Meu Drive" on this computer (most likely first)."""
    system = system or sys.platform
    home = Path(home or Path.home())
    found = []
    if system.startswith('win'):
        for letter in drive_letters if drive_letters is not None else string.ascii_uppercase[2:]:
            for name in DRIVE_ROOTS:
                candidate = Path(f'{letter}:\\') / name
                if exists(candidate):
                    found.append(candidate)
        for name in ('Google Drive', *DRIVE_ROOTS):
            candidate = home / name  # older "Backup and Sync" and mirrored setups
            if exists(candidate):
                found.append(candidate)
    elif system == 'darwin':
        cloud = home / 'Library' / 'CloudStorage'
        try:
            accounts = sorted(p for p in cloud.iterdir() if p.name.startswith('GoogleDrive'))
        except OSError:
            accounts = []
        for account in accounts:
            for name in DRIVE_ROOTS:
                if exists(account / name):
                    found.append(account / name)
        if exists(home / 'Google Drive'):
            found.append(home / 'Google Drive')
    return list(dict.fromkeys(found))


def suggested_folder(drive_root):
    """The folder documents go to inside "Meu Drive": a "Receitas" folder of their own."""
    return Path(drive_root) / RECEITAS


def describe_folder(path):
    """Short, friendly name for the status line, e.g. "Meu Drive › Receitas"."""
    parts = Path(path).parts
    for i, part in enumerate(parts):
        if part in DRIVE_ROOTS or part == 'Google Drive':
            return ' › '.join(parts[i:])
    return str(path)


def test_sync(root):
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


def _with_retries(action, attempts=3, wait=0.6, sleep=time.sleep):
    """Google Drive for desktop sometimes holds a file for a moment while it uploads it."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            sleep(wait * (2**attempt))
    return None


def sync_local(path, root, iso, sleep=time.sleep):
    if root and not Path(root).is_dir() and Path(root).parent.is_dir() and Path(root).name == RECEITAS:
        Path(root).mkdir(exist_ok=True)  # the "Receitas" folder inside Meu Drive is ours to create
    return _with_retries(lambda: _sync_local(path, root, iso), sleep=sleep)


def _sync_local(path, root, iso):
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


def api_error(exc):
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


def connect_drive(settings, token_path, interactive=False):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        token = Path(token_path)
        creds = None
        if token.exists():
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


def quote(s):
    return s.replace('\\', '\\\\').replace("'", "\\'")


def lookup(drive, q):
    out = []
    page = None
    while True:
        res = (
            drive.files()
            .list(
                q=q + ' and trashed = false',
                fields='nextPageToken, files(id,name,mimeType,webViewLink)',
                pageToken=page,
                pageSize=100,
            )
            .execute(num_retries=RETRIES)
        )
        out += res.get('files', [])
        page = res.get('nextPageToken')
        if not page:
            return out


def folder(drive, parent, name, marker):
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


def target_folder(drive, settings):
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


def test_api(settings, token_path, drive=None):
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


def upload_drive(path, settings, iso, token_path, recipe_id, drive=None):
    try:
        from googleapiclient.http import MediaFileUpload

        drive = drive if drive is not None else connect_drive(settings, token_path)
        parent = target_folder(drive, settings)
        daily = folder(drive, parent, day_name(iso), iso)
        remember_folders(Path(token_path).parent, parent, iso, daily)
        src = Path(path)
        marker = hashlib.sha256(
            (
                recipe_id + '|' + iso + '|' + src.name + '|' + hashlib.sha256(src.read_bytes()).hexdigest()
            ).encode()
        ).hexdigest()
        existing = lookup(
            drive,
            f"'{quote(daily)}' in parents and appProperties has {{ key='receitaExport' and value='{marker}' }}",
        )
        if existing:
            return existing[0].get('webViewLink') or 'https://drive.google.com/open?id=' + existing[0]['id']
        name = src.stem if settings['drive_convert'] else src.name
        if lookup(drive, f"'{quote(daily)}' in parents and name = '{quote(name)}'"):
            raise ServiceError('drive_conflict', detail='same name in Drive folder')
        body = {'name': name, 'parents': [daily], 'appProperties': {'receitaExport': marker}}
        if settings['drive_convert']:
            body['mimeType'] = 'application/vnd.google-apps.document'
        res = (
            drive.files()
            .create(
                body=body,
                media_body=MediaFileUpload(str(src), mimetype=DOCX, resumable=False),
                fields='id,webViewLink',
            )
            .execute(num_retries=RETRIES)
        )
        return res.get('webViewLink') or 'https://drive.google.com/open?id=' + res['id']
    except Exception as exc:
        raise api_error(exc) from None


FOLDERS_FILE = 'drive-pastas.json'


def remember_folders(home, root_id, iso, day_id):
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


def folder_url(folder_id):
    return f'https://drive.google.com/drive/folders/{folder_id}'


def recipes_location(settings, home, iso):
    """Where "Abrir pasta das receitas" goes: ``(web_url or None, local_folder)``.

    * Envio direto (api): the day's Drive folder (or the main one), opened on drive.google.com.
    * Google Drive para computador (sync): Drive on the web, searching for the folder (Drive for
      desktop doesn't tell other programs the web address); the synced folder is the fallback.
    * Só no computador: the day's folder in the documents folder.
    """
    local = Path(settings.get('output', '')).expanduser() / day_name(iso)
    mode = settings.get('drive_mode', 'off')
    if mode == 'api':
        try:
            data = json.loads((Path(home) / FOLDERS_FILE).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        days = data.get('days') if isinstance(data.get('days'), dict) else {}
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
