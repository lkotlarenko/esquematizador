"""Imprimir with a choice of printer and number of copies.

* **Windows:** Word opens the document and shows its own print window (printer, copies, pages),
  the one she already knows; when she prints or cancels, Word closes by itself (``system/word.py``,
  asked directly from this program). Without Word, the
  document goes to the default printer through Windows (``desktop.print_file``).
* **macOS and Linux:** the app shows a small window with the printers this computer knows and the
  number of copies, makes a PDF of the document in a temporary folder (with LibreOffice) and hands
  it to the system's printing (``lp``). Without LibreOffice or a printer, the document opens so she
  can use Arquivo → Imprimir.

Nothing here changes the document or leaves files next to it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from receitas.documents import pdf
from receitas.errors import AppError
from receitas.system.word import WordMissing, WordStuck, show_print_window

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
CHOOSING = 15 * 60  # seconds she may take in Word's print window
MAX_COPIES = 20


def uses_word() -> bool:
    """True where Imprimir shows Word's own print window (Windows)."""
    return sys.platform == 'win32'


def print_with_word(docx: Path, show: Callable[..., None] | None = None) -> bool:
    """Show Word's print window for the document. False when this computer has no Word.

    Raises ``AppError('print_failed')`` when Word is there but couldn't print.
    """
    try:
        (show or show_print_window)(str(docx), CHOOSING)
    except WordMissing:
        return False
    except WordStuck:
        raise AppError('print_failed', detail='word print window open too long') from None
    except Exception as exc:
        raise AppError('print_failed', detail=type(exc).__name__) from None
    return True


# --- macOS and Linux -------------------------------------------------------------------------
def can_print_here() -> bool:
    """True where the app can show its own print window (system printing and LibreOffice)."""
    return os.name != 'nt' and shutil.which('lp') is not None and pdf.libreoffice() is not None


def printers(run: Callable[..., Any] = subprocess.run) -> tuple[list[str], str | None]:
    """The printers this computer knows, and the default one (``lpstat``); ``([], None)`` if none."""
    try:
        names = run(['lpstat', '-e'], capture_output=True, text=True, timeout=10, check=False)
        default = run(['lpstat', '-d'], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return [], None
    found = [line.strip() for line in (names.stdout or '').splitlines() if line.strip()]
    chosen = None
    text = (default.stdout or '').strip()
    if ':' in text:
        candidate = text.split(':', 1)[1].strip()
        chosen = candidate if candidate in found else None
    return found, chosen or (found[0] if found else None)


def lp_command(file: Path, printer: str | None, copies: int) -> list[str]:
    """The system's printing command for a PDF."""
    command = ['lp', '-n', str(max(1, min(MAX_COPIES, int(copies))))]
    if printer:
        command += ['-d', printer]
    return command + ['--', str(file)]


def print_document(
    docx: Path, printer: str | None, copies: int, run: Callable[..., Any] = subprocess.run
) -> None:
    """Make a PDF in a temporary folder and send it to the printer (macOS and Linux).

    Raises ``AppError('print_failed')`` when the PDF or the printing doesn't work.
    """
    office = pdf.libreoffice()
    if office is None:
        raise AppError('print_failed', detail='no libreoffice')
    runner = pdf.run_tree if run is subprocess.run else run
    with (
        tempfile.TemporaryDirectory() as out,
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile,
    ):
        try:
            runner(
                pdf.office_command(office, Path(docx), out, profile),
                capture_output=True,
                timeout=pdf.TIMEOUT,
                creationflags=NO_WINDOW,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            raise AppError('print_failed', detail='pdf for printing') from None
        made = Path(out) / (Path(docx).stem + '.pdf')
        if not made.is_file():
            raise AppError('print_failed', detail='no pdf for printing')
        try:
            result = run(lp_command(made, printer, copies), capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.SubprocessError):
            raise AppError('print_failed', detail='lp') from None
        if result.returncode:
            raise AppError('print_failed', detail=f'lp exit {result.returncode}')
