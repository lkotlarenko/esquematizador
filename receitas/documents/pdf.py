"""Save a recipe document as PDF, using the Word she already has (or LibreOffice)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from receitas.errors import AppError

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


# Asks Word (in the background, read-only) to export the PDF; Word always closes. The script is
# fixed, plain text: the two file names travel in environment variables (which keep accents and
# apostrophes intact), so nothing is encoded or generated per document.
WORD_SCRIPT = '; '.join(
    [
        "$ErrorActionPreference = 'Stop'",
        '$word = New-Object -ComObject Word.Application',
        '$word.Visible = $false',
        '$word.DisplayAlerts = 0',
        'try { $doc = $word.Documents.Open($env:ESQ_WORD_DOCX, $false, $true)',
        '$doc.ExportAsFixedFormat($env:ESQ_WORD_PDF, 17)',  # 17 = PDF
        '$doc.Close($false) } finally { $word.Quit() }',
    ]
)


def word_command(shell: Path) -> list[str]:
    """How PowerShell is asked to run ``WORD_SCRIPT`` (no hidden-window or encoded-command switches)."""
    return [str(shell), '-NoProfile', '-NonInteractive', '-Command', WORD_SCRIPT]


def word_environment(docx: Path, pdf: Path) -> dict[str, str]:
    """The environment for ``word_command``: this process's, plus the two file names."""
    return dict(os.environ, ESQ_WORD_DOCX=str(docx), ESQ_WORD_PDF=str(pdf))


def libreoffice() -> Path | None:
    """LibreOffice's command-line program, when installed."""
    for name in ('soffice', 'libreoffice'):
        found = shutil.which(name)
        if found:
            return Path(found)
    return MAC_OFFICE if sys.platform == 'darwin' and MAC_OFFICE.is_file() else None


def powershell() -> Path | None:
    """Windows PowerShell (it asks Word to save the PDF); None elsewhere."""
    if os.name != 'nt':
        return None
    root = os.environ.get('SystemRoot') or r'C:\Windows'
    candidate = Path(root) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    if candidate.is_file():
        return candidate
    found = shutil.which('powershell')
    return Path(found) if found else None


def save_pdf(docx: Path, run: Callable[..., Any] = subprocess.run) -> Path:
    """Create the PDF and return its path. Raises AppError ('pdf_unavailable' or 'pdf_failed')."""
    docx = Path(docx)
    if not docx.is_file():
        raise AppError('file_missing', detail='pdf: document missing')
    target = pdf_path(docx)
    shell = powershell()
    if shell is not None:
        result = _run(run, word_command(shell), env=word_environment(docx, target))
        if target.is_file():
            return target
        office = libreoffice()  # no Word (or it failed): try LibreOffice before giving up
        if office is None:
            # 80040154 = "class not registered": Word is not installed (same code in every language).
            missing = b'80040154' in (result.stderr or b'') + (result.stdout or b'')
            kind = 'pdf_unavailable' if missing else 'pdf_failed'
            raise AppError(kind, detail=f'word exit {result.returncode}')
    else:
        office = libreoffice()
        if office is None:
            raise AppError('pdf_unavailable', detail='no word or libreoffice')
    with tempfile.TemporaryDirectory() as out:
        result = _run(run, [str(office), '--headless', '--convert-to', 'pdf', '--outdir', out, str(docx)])
        made = Path(out) / (docx.stem + '.pdf')
        if not made.is_file():
            raise AppError('pdf_failed', detail=f'libreoffice exit {result.returncode}')
        shutil.move(str(made), target)
    return target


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
