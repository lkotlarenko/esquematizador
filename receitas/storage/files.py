"""Atomic, never-overwrite file helpers and safe file names."""

from __future__ import annotations

import errno
import json
import os
import re
import shutil
import tempfile
import time
import unicodedata
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

READABLE_LIMIT = 4_000  # characters: settings stay readable; a day's history is written compact


def json_text(data: Any) -> str:
    """JSON in one piece, made by Python's fast built-in encoder.

    ``json.dump(..., indent=2)`` uses the slow pure-Python encoder and writes thousands of tiny
    pieces; done in the background for every finished recipe it kept Python busy enough to make
    the window stutter on Windows. Small files keep the indented, readable layout.
    """
    text = json.dumps(data, ensure_ascii=False)
    if len(text) <= READABLE_LIMIT:
        text = json.dumps(data, ensure_ascii=False, indent=2)
    return text


REPLACE_TRIES = 4
REPLACE_WAIT = 0.12  # seconds; doubled after each try


def replace_file(
    source: str | Path, target: str | Path, sleep: Callable[[float], None] | None = None
) -> None:
    """``os.replace``, tried a few times when Windows says the target is in use.

    An antivirus, the search indexer or a sync tool (OneDrive, Google Drive) may hold a file
    for a fraction of a second right after it changes; one refusal shouldn't become an error.
    """
    pause = sleep or time.sleep
    wait = REPLACE_WAIT
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == REPLACE_TRIES - 1:
                raise
            pause(wait)
            wait *= 2


def atomic_json(path: str | Path, data: Any) -> None:
    """Write JSON so a crash never leaves a half-written file (temporary file, then replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json_text(data)
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        replace_file(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_json_if_changed(
    path: str | Path, data: Any, write: Callable[[Path, Any], None] | None = None
) -> bool:
    """``atomic_json`` unless the file already holds exactly this; True when it was written.

    Reading a small file is much cheaper than writing and syncing it (and, on Windows, than the
    antivirus scan every new file gets). The file itself is compared, so it doesn't matter who
    wrote it last.
    """
    path = Path(path)
    text = json_text(data)
    try:
        if path.read_text(encoding='utf-8') == text:
            return False
    except (OSError, UnicodeError):
        pass
    (write or atomic_json)(path, data)
    return True


def read_json(path: str | Path, default: Any) -> Any:
    """The JSON in ``path``, or ``default`` when the file doesn't exist."""
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding='utf-8'))


def day_name(iso: str) -> str:
    """A day as folder names show it: ``01-12-26``."""
    return date.fromisoformat(iso).strftime('%d-%m-%y')


def safe_filename(name: str) -> str:
    """A file name every system accepts (no forbidden characters, sensible length)."""
    s = (
        re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', unicodedata.normalize('NFC', name))
        .strip(' .')[:120]
        .rstrip(' .')
        or 'Receita'
    )
    if s.split('.')[0].rstrip().upper() in {
        'CON',
        'PRN',
        'AUX',
        'NUL',
        'CONIN$',
        'CONOUT$',
        *(f'COM{i}' for i in '123456789¹²³'),
        *(f'LPT{i}' for i in '123456789¹²³'),
    }:
        s = '_' + s
    return s


def xml_safe(text: str) -> str:
    """The text without characters Word documents can't contain."""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', '', text)


def publish_file(temp: Path | str, dest: Path) -> None:
    """Publish a complete staged file without overwriting an existing document."""
    temp, dest = Path(temp), Path(dest)
    if os.name == 'nt':
        os.rename(temp, dest)  # Windows rename refuses existing destinations.
        return
    try:
        os.link(temp, dest)
        return
    except FileExistsError:
        raise
    except OSError as exc:
        if exc.errno not in (
            errno.EPERM,
            errno.EACCES,
            errno.ENOTSUP,
            errno.EXDEV,
            errno.ENOSYS,
            errno.EMLINK,
        ):
            raise
    # Some synced or removable filesystems do not support hard links.
    with dest.open('xb') as out:
        try:
            with temp.open('rb') as src:
                shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            dest.unlink(missing_ok=True)
            raise


def atomic_text(path: Path, text: str) -> None:
    """Write text so a crash never leaves a half-written file (temporary file, then replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.tmp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        replace_file(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
