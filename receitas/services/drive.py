"""Google Drive: copy into a synced folder or upload through the API."""

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from receitas.services.http import ServiceError
from receitas.storage.files import atomic_text, day_name, publish_file


def sync_local(path, root, iso):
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
        atomic_text(token, creds.to_json())
        return build('drive', 'v3', credentials=creds, cache_discovery=False)
    except ServiceError:
        raise
    except Exception:
        raise ServiceError('drive_not_connected', detail='authorization flow failed') from None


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
            .execute(num_retries=2)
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
        .execute()['id']
    )


def upload_drive(path, settings, iso, token_path, recipe_id, drive=None):
    try:
        from googleapiclient.http import MediaFileUpload

        drive = drive if drive is not None else connect_drive(settings, token_path)
        parent = settings['drive_parent'].strip()
        if '/folders/' in parent:
            parent = parent.split('/folders/', 1)[1].split('?', 1)[0].split('/', 1)[0]
        if parent:
            info = drive.files().get(fileId=parent, fields='id,mimeType,trashed').execute(num_retries=2)
            if info.get('mimeType') != FOLDER or info.get('trashed'):
                raise ServiceError('drive_folder', detail='parent is not a folder')
        else:
            parent = folder(drive, 'root', 'Receitas', 'root')
        daily = folder(drive, parent, day_name(iso), iso)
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
            .execute()
        )
        return res.get('webViewLink') or 'https://drive.google.com/open?id=' + res['id']
    except ServiceError:
        raise
    except Exception:
        raise ServiceError('drive_failed', detail='upload failed') from None
