"""Many changes at once, shown as one picture (Windows).

When a busy area changes many controls together (choosing another part in Modelos, opening
another template, switching between light and dark), Windows repaints each control as soon as
it changes, so the area seemed to redraw piece by piece. ``batched`` asks Windows to hold the
painting of that area (``WM_SETREDRAW``), lets Tk apply every change and lay it out, then lets
Windows paint the whole area once (``RedrawWindow``). Everywhere else, or if anything goes
wrong, it simply runs the changes as before. Nested uses only pause and resume once.
"""

from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from weakref import WeakSet

from receitas.ui import steady

WM_SETREDRAW = 0x000B
RDW_INVALIDATE = 0x0001
RDW_ERASE = 0x0004
RDW_ALLCHILDREN = 0x0080
RDW_UPDATENOW = 0x0100
RDW_FRAME = 0x0400
REDRAW_FLAGS = RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_FRAME | RDW_UPDATENOW

JUMP = 100  # a window that changes this many pixels at once was maximised or restored, not dragged

HIDDEN: WeakSet[tk.Misc] = WeakSet()  # windows not shown yet (kept by ui/present)
_held: dict[int, int] = {}  # window handle -> how many ``batched`` blocks hold it


def _user32() -> Any:
    if sys.platform != 'win32':
        return None
    try:
        import ctypes

        return ctypes.windll.user32
    except (AttributeError, OSError):
        return None


def _hidden(widget: tk.Misc) -> bool:
    try:
        return widget.winfo_toplevel() in HIDDEN
    except (AttributeError, tk.TclError):
        return False


def calm_resize(window: tk.Tk | tk.Toplevel) -> None:
    """Maximising or restoring an open window shows its new layout in one repaint (Windows).

    A layout settles from the outside in, one level at a time, and each level used to be seen.
    """
    if sys.platform != 'win32':
        return
    last = [window.winfo_width(), window.winfo_height()]

    def changed(event: tk.Event) -> None:
        if event.widget is not window:
            return
        jump = max(abs(event.width - last[0]), abs(event.height - last[1]))
        last[:] = event.width, event.height
        if jump >= JUMP:
            with batched(window):
                window.update_idletasks()
                steady.flush(window)

    window.bind('<Configure>', changed, add='+')


@contextmanager
def batched(widget: tk.Misc, user32: Any = None) -> Iterator[None]:
    """Apply the changes made inside the block and show them in a single repaint (Windows)."""
    api = user32 if user32 is not None else _user32()
    handle = 0
    if api is not None:
        try:
            # (A window on its way to the screen is painted once anyway, when it is complete.)
            if widget.winfo_viewable() and not _hidden(widget):
                handle = int(widget.winfo_id())
        except (tk.TclError, ValueError):
            handle = 0
    if not handle:
        yield
        return
    outermost = _held.get(handle, 0) == 0
    _held[handle] = _held.get(handle, 0) + 1
    try:
        if outermost:
            api.SendMessageW(handle, WM_SETREDRAW, 0, 0)
        yield
        if outermost:
            # Tk lays out and draws on its idle passes: run them while painting is held.
            try:
                widget.update_idletasks()
            except tk.TclError:
                pass  # the window closed inside the block: nothing left to lay out
    finally:
        _held[handle] -= 1
        if _held[handle] <= 0:
            del _held[handle]
            try:
                api.SendMessageW(handle, WM_SETREDRAW, 1, 0)
                api.RedrawWindow(handle, None, None, REDRAW_FLAGS)
            except Exception:  # painting comes back on its own at the next change
                pass
