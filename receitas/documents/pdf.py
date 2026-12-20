"""Save a recipe document as PDF, using the Word she already has (or LibreOffice).

Word is asked directly, inside this program (``system/word.py``); LibreOffice runs as its own
program, with a private settings folder each time.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from receitas.errors import AppError
from receitas.system.word import WordMissing, WordStuck, export_pdf

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


TIMEOUT = 180


MAC_OFFICE = Path('/Applications/LibreOffice.app/Contents/MacOS/soffice')


def pdf_path(docx: Path) -> Path:
    """Next to the document, never over an existing file."""
    docx = Path(docx)
    path, i = docx.with_suffix('.pdf'), 2
    while path.exists():
        path = docx.with_name(f'{docx.stem} ({i}).pdf')
        i += 1
    return path


def libreoffice() -> Path | None:
    """LibreOffice's command-line program, when installed."""
    for name in ('soffice', 'libreoffice'):
        found = shutil.which(name)
        if found:
            return Path(found)
    return MAC_OFFICE if sys.platform == 'darwin' and MAC_OFFICE.is_file() else None


def uses_word() -> bool:
    """True where Word is asked first (Windows); LibreOffice is the fallback everywhere."""
    return os.name == 'nt'


def save_pdf(
    docx: Path, run: Callable[..., Any] = subprocess.run, word: Callable[..., None] | None = None
) -> Path:
    """Create the PDF and return its path. Raises AppError ('pdf_unavailable' or 'pdf_failed')."""
    docx = Path(docx)
    if not docx.is_file():
        raise AppError('file_missing', detail='pdf: document missing')
    target = pdf_path(docx)
    if word is not None or uses_word():
        failure = ''
        try:
            (word or export_pdf)(str(docx), str(target), TIMEOUT)
        except WordStuck:
            raise AppError('pdf_failed', detail='timeout') from None
        except WordMissing:
            failure = 'no word'
        except Exception as exc:  # Word refused this document: LibreOffice may still manage
            failure = f'word: {type(exc).__name__} {getattr(exc, "winerror", "") or ""}'.strip()
        if target.is_file():
            return target
        office = libreoffice()
        if office is None:
            raise AppError(
                'pdf_unavailable' if failure == 'no word' else 'pdf_failed', detail=failure or 'word'
            )
    else:
        office = libreoffice()
        if office is None:
            raise AppError('pdf_unavailable', detail='no word or libreoffice')
    runner = run_tree if run is subprocess.run else run
    with (
        tempfile.TemporaryDirectory() as out,
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile,
    ):
        result = _run(runner, office_command(office, docx, out, profile))
        made = Path(out) / (docx.stem + '.pdf')
        if not made.is_file():
            raise AppError('pdf_failed', detail=f'libreoffice exit {result.returncode}')
        shutil.move(str(made), target)
    return target


def office_command(office: Path, docx: Path, out: str, profile: str) -> list[str]:
    """LibreOffice's conversion, with its own settings folder for this one document.

    With her settings folder, a LibreOffice she has open (or one left stuck) makes the conversion
    end at once without a PDF; a separate folder each time avoids both.
    """
    return [
        str(office),
        f'-env:UserInstallation={Path(profile).resolve().as_uri()}',
        '--headless',
        '--convert-to',
        'pdf',
        '--outdir',
        out,
        str(docx),
    ]


def close_tree(pid: int) -> None:
    """End a program and everything it started (LibreOffice's launcher starts the real program)."""
    try:
        if sys.platform == 'win32':
            subprocess.run(
                ['taskkill', '/T', '/F', '/PID', str(pid)],
                capture_output=True,
                creationflags=NO_WINDOW,
                check=False,
                timeout=30,
            )
        else:
            os.killpg(pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass  # already gone


def run_tree(
    command: list[str],
    capture_output: bool = True,
    timeout: float | None = None,
    creationflags: int = 0,
    check: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Like ``subprocess.run``, but a program that takes too long is closed with all it started."""
    pipe = subprocess.PIPE if capture_output else None
    child = subprocess.Popen(
        command,
        stdout=pipe,
        stderr=pipe,
        creationflags=creationflags,
        start_new_session=os.name != 'nt',
        env=env,
    )
    try:
        out, err = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        close_tree(child.pid)
        child.kill()
        out, err = child.communicate()
        raise subprocess.TimeoutExpired(command, timeout or 0, output=out, stderr=err) from None
    return subprocess.CompletedProcess(command, child.returncode, out, err)


def _run(run: Callable[..., Any], command: list[str], env: dict[str, str] | None = None) -> Any:
    extra: dict[str, Any] = {'env': env} if env is not None else {}
    try:
        return run(
            command, capture_output=True, timeout=TIMEOUT, creationflags=NO_WINDOW, check=False, **extra
        )
    except subprocess.TimeoutExpired:
        raise AppError('pdf_failed', detail='timeout') from None
    except OSError as exc:
        raise AppError('pdf_failed', detail=type(exc).__name__) from None
