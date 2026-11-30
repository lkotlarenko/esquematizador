"""Validation and recoverable local state. Invalid data is quarantined, never silently erased."""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from .core import DEFAULTS, ID_RE, parse_email

STATUSES = {
    'pending',
    'processing',
    'grounded',
    'review',
    'error',
    'approved',
    'saved',
    'uploaded',
    'save_error',
    'upload_error',
}


def atomic_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.tmp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def load_recoverable(path, default, validator, notices):
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        return validator(data)
    except FileNotFoundError:
        return default
    except (ValueError, TypeError, KeyError, UnicodeError):
        backup = path.with_name(path.name + '.danificado-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        # If quarantine fails, propagate instead of overwriting the only copy.
        path.rename(backup)
        notices.append(
            f'Arquivo de dados inválido: {path.name}. Uma cópia foi preservada em {backup}. Abra a pasta de dados para recuperar as informações.'
        )
        return default


def clean_settings(data, legacy=False):
    """Validate settings and migrate older formats without hardcoding anyone's details.

    ``legacy`` marks data from the pre-3.0 ``settings.json``. Those files stored only
    values the user changed, so missing promo text falls back to the phrase that was
    the default back then, keeping existing documents identical.
    """
    if not isinstance(data, dict):
        raise ValueError('Configuração inválida')
    from .document_format import migrate_settings

    data = migrate_settings(data, legacy=legacy)
    result = dict(DEFAULTS)
    for k, default in DEFAULTS.items():
        if k not in data:
            continue
        v = data[k]
        if type(v) is not type(default):
            raise ValueError('Tipo inválido nas configurações')
        result[k] = v
    for k, lo, hi in [('workers', 1, 6), ('font_size', 10, 16)]:
        result[k] = max(lo, min(hi, result[k]))
    for k, choices in [
        ('theme', ('light', 'dark')),
        ('drive_mode', ('off', 'sync', 'api')),
        ('effort', ('balanced', 'fast', 'careful')),
    ]:
        if result[k] not in choices:
            raise ValueError('Opção desconhecida nas configurações')
    if (
        any(not result[k].strip() for k in ('output', 'model', 'cleanup_model', 'prompt'))
        or '$IngredientsList$' not in result['template']
    ):
        raise ValueError('Configuração incompleta')
    return result


def clean_rows(data):
    if not isinstance(data, list):
        raise ValueError('Histórico inválido')
    result = []
    seen = set()
    for row in data:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get('id'), str)
            or not ID_RE.fullmatch(row['id'])
            or row['id'] in seen
        ):
            raise ValueError('Receita inválida ou duplicada')
        seen.add(row['id'])
        base = parse_email('https://youtu.be/' + row['id'])[0][0]
        for k, v in row.items():
            if k in base and type(v) is not type(base[k]):
                raise ValueError('Campo inválido no histórico')
            base[k] = v
        if base['status'] not in STATUSES:
            raise ValueError('Estado inválido')
        if 'extraction_status' not in row:
            base['extraction_status'] = (
                row.get('status')
                if row.get('status') in ('pending', 'grounded', 'review', 'error')
                else 'review'
            )
        if base['extraction_status'] not in ('pending', 'grounded', 'review', 'error', 'processing'):
            raise ValueError('Estado de extração inválido')
        for e in base['evidence']:
            if (
                not isinstance(e, dict)
                or type(e.get('line')) is not int
                or e['line'] < 1
                or not isinstance(e.get('quote'), str)
            ):
                raise ValueError('Evidência inválida')
        if base['source_kind'] not in ('description', 'transcript') or any(
            not isinstance(v, str) for v in base['issues']
        ):
            raise ValueError('Fonte inválida')
        for k in ('document_ingredients', 'document_source_kind', 'document_extraction_status'):
            if k in base and not isinstance(base[k], str):
                raise ValueError('Referência de documento inválida')
        if any(
            k in base and type(base[k]) is not bool
            for k in ('document_warning', 'document_approved', 'document_bullets')
        ):
            raise ValueError('Referência de documento inválida')
        if base['status'] == 'processing':
            base['status'] = 'pending'
        result.append(base)
    return result


def clean_draft(data):
    if not isinstance(data, str):
        raise ValueError('Rascunho inválido')
    return data


def clean_cleared(data):
    if not isinstance(data, dict):
        raise ValueError('Cópia inválida')
    return {'rows': clean_rows(data['rows']), 'input': clean_draft(data.get('input', ''))}


def diagnostic(home, exc, context):
    """Record exception class and frame names only, never raw API payloads or keys."""
    import traceback

    try:
        p = Path(home) / 'runtime.log'
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and p.stat().st_size > 512_000:
            os.replace(p, p.with_suffix('.log.1'))
        with p.open('a', encoding='utf-8') as f:
            f.write(f'{datetime.now().isoformat(timespec="seconds")} | {context} | {type(exc).__name__}\n')
            for frame in traceback.extract_tb(exc.__traceback__):
                f.write(f'  {Path(frame.filename).name}:{frame.lineno} {frame.name}\n')
    except OSError:
        pass


class AlreadyRunning(Exception):
    pass


class InstanceLock:
    """OS-owned lock: automatically released if the process exits or crashes."""

    def __init__(self, path):
        self.path = Path(path)
        self.file = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        f = self.path.open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt

                if f.tell() == 0:
                    f.write(b'0')
                    f.flush()
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            f.close()
            if exc.errno in (11, 13, 35, 36):
                raise AlreadyRunning() from None
            raise
        self.file = f
        return self

    def __exit__(self, *args):
        if self.file:
            self.file.close()
            self.file = None
