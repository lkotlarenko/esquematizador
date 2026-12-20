"""Asking the Word she already has to save a PDF or show its print window (Windows only).

The app talks to Word directly, the documented way programs use Office ("COM", through the small
``comtypes`` library), inside this program. Before 3.15 it started PowerShell with a script for
this; a program starting PowerShell to drive Office is a pattern antivirus programs distrust, so
that is gone.

Word runs in its own process. If it gets stuck, the Word *this* call started (never one she had
open) is closed, so the document isn't left locked by a hidden Word. Those processes are found by
comparing the list of running Word programs before and after (Windows' own process list, read
through ``ctypes``; nothing else is started).
"""

from __future__ import annotations

import gc
import os
import signal
import sys
import threading
import traceback
from collections.abc import Callable
from typing import Any

# Word isn't installed: REGDB_E_CLASSNOTREG, or CO_E_CLASSSTRING when even its name is unknown.
CLASS_NOT_REGISTERED = (-2147221164, 0x80040154, -2147221005, 0x800401F3)
WORD_EXE = 'winword.exe'


class WordMissing(Exception):
    """This computer has no Word to ask."""


class WordStuck(Exception):
    """Word didn't finish in time (the Word started for it was closed)."""


def word_processes() -> set[int]:
    """The process numbers of every Word running now (empty outside Windows or on failure)."""
    if sys.platform != 'win32':
        return set()
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ('dwSize', wintypes.DWORD),
            ('cntUsage', wintypes.DWORD),
            ('th32ProcessID', wintypes.DWORD),
            ('th32DefaultHeapID', ctypes.c_size_t),
            ('th32ModuleID', wintypes.DWORD),
            ('cntThreads', wintypes.DWORD),
            ('th32ParentProcessID', wintypes.DWORD),
            ('pcPriClassBase', ctypes.c_long),
            ('dwFlags', wintypes.DWORD),
            ('szExeFile', ctypes.c_wchar * 260),
        ]

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return set()
    found: set[int] = set()
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == WORD_EXE:
                found.add(int(entry.th32ProcessID))
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return found


def close_processes(pids: set[int], kill: Callable[[int, int], None] | None = None) -> list[int]:
    """End these processes (the Word started for a call that got stuck); returns the ones closed."""
    kill = kill or os.kill
    closed = []
    for pid in sorted(pids):
        try:
            kill(pid, signal.SIGTERM)  # on Windows this ends the process right away
            closed.append(pid)
        except OSError:
            pass  # already gone
    return closed


def allow_in_front(pids: set[int]) -> None:
    """Let this Word come to the front (Windows keeps other programs behind the one in use)."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes

        for pid in pids:
            ctypes.windll.user32.AllowSetForegroundWindow(pid)
    except (AttributeError, OSError):
        pass


def _missing(exc: BaseException) -> bool:
    codes = [getattr(exc, 'winerror', None), getattr(exc, 'hresult', None), *getattr(exc, 'args', ())[:1]]
    return any(code in CLASS_NOT_REGISTERED for code in codes if isinstance(code, int))


def _open_word() -> Any:
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()
    return comtypes.client.CreateObject('Word.Application', dynamic=True)


def _done_with_com() -> None:
    try:
        import comtypes

        comtypes.CoUninitialize()
    except (ImportError, OSError):
        pass


def with_word(
    action: Callable[[Any, set[int]], None],
    timeout: float,
    opener: Callable[[], Any] = _open_word,
    processes: Callable[[], set[int]] = word_processes,
    finish: Callable[[], None] = _done_with_com,
    closer: Callable[[set[int]], list[int]] = close_processes,
) -> None:
    """Start a hidden Word, run ``action(word, started_processes)``, and always quit that Word.

    Raises ``WordMissing`` (no Word here), ``WordStuck`` (it took longer than ``timeout``; the
    Word started for it is closed) or the error the action raised.
    """
    outcome: dict[str, Any] = {}
    started: set[int] = set()

    def work() -> None:
        word = None
        try:
            before = processes()
            try:
                word = opener()
            except Exception as exc:
                outcome['error'] = WordMissing() if _missing(exc) else exc
                return
            started.update(processes() - before)
            word.DisplayAlerts = 0
            action(word, set(started))
        except Exception as exc:
            outcome['error'] = exc
        finally:
            if word is not None:
                try:
                    word.Quit(0)  # wdDoNotSaveChanges: her documents are never touched
                except Exception:
                    pass
            # Every Word object is let go *before* COM closes for this thread: one released
            # afterwards (the variable here, or the document kept alive by an error's traceback)
            # can crash the program on Windows.
            word = None
            error = outcome.get('error')
            if error is not None and error.__traceback__ is not None:
                traceback.clear_frames(error.__traceback__)
            gc.collect()
            finish()

    thread = threading.Thread(target=work, name='word', daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        closer(set(started))  # stuck: close the Word started for this, so nothing stays locked
        raise WordStuck()
    if 'error' in outcome:
        raise outcome['error']


def export_pdf(docx: str, pdf: str, timeout: float, **parts: Any) -> None:
    """Word saves the document as PDF (read-only, never changing the document)."""

    def action(word: Any, _started: set[int]) -> None:
        word.Visible = False
        doc = word.Documents.Open(docx, False, True)  # ConfirmConversions=False, ReadOnly=True
        try:
            doc.ExportAsFixedFormat(pdf, 17)  # wdExportFormatPDF
        finally:
            doc.Close(0)

    with_word(action, timeout, **parts)


def show_print_window(docx: str, timeout: float, **parts: Any) -> None:
    """Word opens the document and shows its own print window (printer, copies, pages); after she
    prints, it waits for the pages to be sent (closing earlier would cancel them)."""

    def action(word: Any, started: set[int]) -> None:
        import time

        word.Visible = True
        allow_in_front(started)
        doc = word.Documents.Open(docx, False, True)
        try:
            doc.Activate()
            word.Dialogs.Item(88).Show()  # wdDialogFilePrint
            waited = 0
            while getattr(word, 'BackgroundPrintingStatus', 0) and waited < 120:
                time.sleep(1)
                waited += 1
        finally:
            doc.Close(0)

    with_word(action, timeout, **parts)
