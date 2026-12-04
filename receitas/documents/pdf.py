"""Save a recipe document as PDF, using the Word she already has (or LibreOffice)."""

from __future__ import annotations

import os
import re
import shutil
import signal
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
        # Note which Word this script starts (never one she already had open), so the app can
        # close it if the export gets stuck: a hidden Word would keep the document locked.
        '$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)',
        '$word = New-Object -ComObject Word.Application',
        '$mine = @(Get-Process WINWORD -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | ForEach-Object Id)',
        "[Console]::Out.WriteLine('WORD_PID ' + ($mine -join ','))",
        '[Console]::Out.Flush()',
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


class TookTooLong(AppError):
    """The PDF export didn't finish in time (``output`` is what the script printed until then)."""

    def __init__(self, output: bytes) -> None:
        super().__init__('pdf_failed', detail='timeout')
        self.output = output


def word_pids(output: bytes | str | None) -> list[int]:
    """The process numbers of the Word the script started, as it printed them."""
    text = output.decode('utf-8', 'replace') if isinstance(output, bytes) else (output or '')
    match = re.search(r'WORD_PID ([\d,]+)', text)
    return [int(n) for n in match.group(1).split(',') if n] if match else []


def close_word(output: bytes | str | None, kill: Callable[[int, int], None] | None = None) -> list[int]:
    """Close the hidden Word started for a PDF that got stuck or failed; returns the numbers closed."""
    kill = kill or os.kill
    closed = []
    for pid in word_pids(output):
        try:
            kill(pid, signal.SIGTERM)  # on Windows this ends the process right away
            closed.append(pid)
        except OSError:
            pass  # already gone (Word quit by itself)
    return closed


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
        try:
            result = _run(run, word_command(shell), env=word_environment(docx, target))
        except TookTooLong as exc:
            close_word(exc.output)  # stuck: close the hidden Word it started
            raise
        if result.returncode:
            close_word(result.stdout)  # failed half-way: make sure that Word is gone too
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
        if os.name == 'nt':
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
    except subprocess.TimeoutExpired as exc:
        raise TookTooLong(exc.stdout or b'') from None
    except OSError as exc:
        raise AppError('pdf_failed', detail=type(exc).__name__) from None
