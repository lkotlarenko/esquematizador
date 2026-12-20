"""Recoverable local state: validation, quarantine, diagnostics and the single-instance lock."""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import IO, Any, TypeVar

from receitas.domain.parsing import ID_RE, parse_email
from receitas.domain.stats import clean_metrics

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


T = TypeVar('T')


def load_recoverable(path: str | Path, default: T, validator: Callable[[Any], T], notices: list[str]) -> T:
    """Read and validate a JSON file; a damaged one is kept aside (renamed) and ``default`` used."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        return validator(data)
    except FileNotFoundError:
        return default
    except (ValueError, TypeError, KeyError, UnicodeError):
        backup = path.with_name(path.name + '.danificado-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        try:
            path.rename(backup)
        except OSError:
            # Some synced or locked folders refuse renames; a copy still protects the data.
            # If even copying fails, propagate instead of overwriting the only copy.
            shutil.copy2(path, backup)
        notices.append(
            f'Arquivo de dados inválido: {path.name}. Uma cópia foi preservada em {backup}. Abra a pasta de dados para recuperar as informações.'
        )
        return default


def clean_row(row: Any, seen: set[str]) -> dict[str, Any]:
    """Validate one history entry; raise ValueError when it cannot be trusted."""
    if (
        not isinstance(row, dict)
        or not isinstance(row.get('id'), str)
        or not ID_RE.fullmatch(row['id'])
        or row['id'] in seen
    ):
        raise ValueError('Receita inválida ou duplicada')
    base = parse_email('https://youtu.be/' + row['id'])[0][0]
    for k, v in row.items():
        if k in base and type(v) is not type(base[k]):
            raise ValueError('Campo inválido no histórico')
        base[k] = v
    if base['status'] not in STATUSES:
        raise ValueError('Estado inválido')
    if 'extraction_status' not in row:
        base['extraction_status'] = (
            row.get('status') if row.get('status') in ('pending', 'grounded', 'review', 'error') else 'review'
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
    if base['list_source'] not in ('', 'description', 'comment', 'captions', 'audio'):
        base['list_source'] = ''  # from a newer version, or edited by hand: worked out again when shown
    for k in ('document_ingredients', 'document_source_kind', 'document_extraction_status'):
        if k in base and not isinstance(base[k], str):
            raise ValueError('Referência de documento inválida')
    if any(
        k in base and type(base[k]) is not bool
        for k in ('document_warning', 'document_approved', 'document_bullets')
    ):
        raise ValueError('Referência de documento inválida')
    if 'metrics' in base:
        # Statistics are a nice extra: a damaged record is dropped, never the recipe.
        metrics = clean_metrics(base['metrics'])
        if metrics is None:
            del base['metrics']
        else:
            base['metrics'] = metrics
    if base['status'] == 'processing':
        base['status'] = 'pending'
    seen.add(row['id'])
    return base


def clean_rows(data: Any, rejected: list[Any] | None = None) -> list[dict[str, Any]]:
    """Validate a day's history.

    With ``rejected`` (a list), invalid entries are collected there and the rest of
    the day still loads. Without it, any invalid entry rejects the whole list.
    """
    if not isinstance(data, list):
        raise ValueError('Histórico inválido')
    result = []
    seen: set[str] = set()
    for row in data:
        try:
            result.append(clean_row(row, seen))
        except (ValueError, TypeError, KeyError, AttributeError):
            if rejected is None:
                raise ValueError('Receita inválida ou duplicada') from None
            rejected.append(row)
    return result


def load_rows(path: str | Path, notices: list[str]) -> list[dict[str, Any]]:
    """Load a day's history, setting aside only the entries that are damaged."""
    rejected: list[Any] = []
    empty: list[dict[str, Any]] = []
    rows = load_recoverable(path, empty, lambda data: clean_rows(data, rejected), notices)
    if rejected:
        path = Path(path)
        backup = path.with_name(f'{path.stem}.ignoradas-{datetime.now():%Y%m%d-%H%M%S-%f}.json')
        try:
            backup.write_text(
                json.dumps(rejected, ensure_ascii=False, indent=2, default=str), encoding='utf-8'
            )
            where = f' Uma cópia foi guardada em {backup}.'
        except OSError:
            where = ''
        count = len(rejected)
        notices.append(
            f'{count} {"receita danificada foi ignorada" if count == 1 else "receitas danificadas foram ignoradas"} '
            f'no histórico de {path.stem}. As demais foram carregadas normalmente.{where}'
        )
    return rows


def clean_draft(data: object) -> str:
    """The saved draft of the paste box; raises ValueError when damaged."""
    if not isinstance(data, str):
        raise ValueError('Rascunho inválido')
    return data


def clean_cleared(data: object) -> dict[str, Any]:
    """The copy kept by "Limpar lista" for undo; raises ValueError when damaged."""
    if not isinstance(data, dict):
        raise ValueError('Cópia inválida')
    return {'rows': clean_rows(data['rows']), 'input': clean_draft(data.get('input', ''))}


def diagnostic(home: str | Path, exc: BaseException, context: str) -> None:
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
    if os.environ.get('ESQUEMATIZADOR_DEBUG'):
        # Developer aid (CI sets it): show the full error, since the log lives in a temp folder.
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)


class AlreadyRunning(Exception):
    """Another copy of the app is already open."""


class InstanceLock:
    """OS-owned lock: automatically released if the process exits or crashes."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.file: IO[bytes] | None = None

    def __enter__(self) -> InstanceLock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        f = self.path.open('a+b')
        try:
            if sys.platform == 'win32':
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

    def __exit__(self, *args: object) -> None:
        if self.file:
            self.file.close()
            self.file = None
