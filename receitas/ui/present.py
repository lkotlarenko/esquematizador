"""How every window opens: built out of sight, then shown once, finished.

Measured on Windows before 3.19, a window went wrong in three ways while it opened: it was shown
while it was still being arranged, it was *re-created* by Windows just after it appeared (changing
who it belongs to, or whether it can be resized, makes Windows build a new frame), and the pauses
came from work that nobody could see yet. The life of a window is now always the same:

1. ``prepare(app, w)`` right after creating it: it is not on the screen and nothing can put it there;
2. title, size, place, owner (``transient``) and ``resizable``: everything that shapes its frame;
3. ``stage(w)`` (optional; ``present`` does it otherwise): the window opens for real at its final
   size, maximised or not, but *cloaked* (Windows) or fully transparent (macOS and Linux). What is
   built from here on is measured against the final size at once;
4. ``present(app, w)``: the layout settles, every re-wrap still waiting is run now
   (``steady.flush``) and the finished window is shown in a single frame. Nothing is left to
   happen afterwards.

A safety timer makes sure that no window is ever left invisible if building it fails.
"""

from __future__ import annotations

import sys
import time
import tkinter as tk
from collections.abc import Callable
from typing import Any
from weakref import WeakKeyDictionary

from receitas.system import compositor
from receitas.ui import redraw, steady

MAX_PASSES = 8
SETTLE_S = 2.0  # a layout that never settles is shown as it is after this long
SAFETY_MS = 2500  # a window that was never presented (an error while building) still appears
WINDOW_EVENTS = 4 | 32 | 2  # Tcl's TCL_WINDOW_EVENTS, TCL_IDLE_EVENTS and TCL_DONT_WAIT


class _Opening:
    """One window on its way to the screen."""

    def __init__(self) -> None:
        self.mode: str | None = None  # 'cloak', 'alpha' or 'hidden', once staged
        self.handle = 0
        self.zoomed = False
        self.busy = False  # settling: the safety timer waits
        self.safety: str | None = None
        self.shown: float | None = None
        #: The app's title-bar painter (dark theme): set right before the window is uncloaked.
        self.frame_theme: Callable[[tk.Misc], object] | None = None


_OPENING: WeakKeyDictionary[tk.Misc, _Opening] = WeakKeyDictionary()


def prepare(app: Any, window: tk.Tk | tk.Toplevel) -> None:
    """Call right after creating the window: it stays out of sight until ``present``."""
    state = _OPENING[window] = _Opening()
    state.frame_theme = getattr(app, 'frame_theme', None)
    redraw.HIDDEN.add(window)
    window.withdraw()
    state.safety = window.after(SAFETY_MS, lambda: _rescue(window))


def pending(window: tk.Misc) -> bool:
    """True while the window this belongs to was prepared and hasn't been shown yet."""
    try:
        window = window.winfo_toplevel()
    except (AttributeError, tk.TclError):
        return False
    state = _OPENING.get(window)
    return state is not None and state.shown is None


def maximise(window: tk.Tk | tk.Toplevel) -> None:
    """Open this prepared window maximised (it is maximised before it is ever visible)."""
    _OPENING[window].zoomed = True


def stage(window: tk.Tk | tk.Toplevel) -> None:
    """Open the window for real, at its final size, without showing it yet."""
    state = _OPENING.get(window)
    if state is None or state.mode is not None:
        return
    window.update_idletasks()  # Windows makes the frame now, while the window is still withdrawn
    state.handle = compositor.frame_handle(window)
    if compositor.cloak(state.handle):
        state.mode = 'cloak'
    else:
        state.mode = 'alpha' if _see_through(window) else 'hidden'
    if state.mode != 'hidden':
        _open(window, state)
        window.update_idletasks()


def _see_through(window: tk.Tk | tk.Toplevel) -> bool:
    try:
        window.attributes('-alpha', 0.0)
        return float(window.attributes('-alpha')) <= 0.01
    except (tk.TclError, ValueError):
        return False


def _open(window: tk.Tk | tk.Toplevel, state: _Opening) -> None:
    if not state.zoomed:
        window.deiconify()
        return
    try:
        window.state('zoomed')  # Windows and macOS
    except tk.TclError:
        window.deiconify()
        try:
            window.attributes('-zoomed', True)  # Linux
        except tk.TclError:
            pass


# --- settling -----------------------------------------------------------------------------------
def _descendants(widget: tk.Misc) -> list[tk.Misc]:
    found: list[tk.Misc] = []
    stack = list(widget.winfo_children())
    while stack:
        child = stack.pop()
        found.append(child)
        stack.extend(child.winfo_children())
    return found


def _signature(window: tk.Misc) -> tuple[int, ...]:
    """Sizes of every piece: when two passes give the same, the layout has settled."""
    sizes: list[int] = []
    for w in (window, *_descendants(window)):
        try:
            sizes += (w.winfo_width(), w.winfo_height())
        except tk.TclError:
            pass
    return tuple(sizes)


def _drain(window: tk.Misc, deadline: float) -> None:
    """Handle the window's own events (sizes, painting) now; timers wait for the window to be shown."""
    if sys.platform != 'win32':
        window.update()  # elsewhere the desktop answers with events of its own: take them all
        return
    while time.monotonic() < deadline and window.tk.dooneevent(WINDOW_EVENTS):
        pass


def settle(window: tk.Tk | tk.Toplevel) -> int:
    """Lay out and paint until nothing changes any more; returns how many passes were needed."""
    deadline = time.monotonic() + SETTLE_S
    last: tuple[int, ...] | None = None
    for passes in range(1, MAX_PASSES + 1):
        window.update_idletasks()
        _drain(window, deadline)
        if not window.winfo_exists():
            return passes
        late = steady.flush(window)  # re-wraps that would otherwise run after the window is visible
        now = _signature(window)
        if (now == last and not late) or time.monotonic() > deadline:
            return passes
        last = now
    return MAX_PASSES


# --- showing --------------------------------------------------------------------------------------
def present(app: Any, window: tk.Tk | tk.Toplevel) -> None:
    """Show a prepared window, laid out and complete, in a single frame."""
    state = _OPENING.get(window)
    if state is None:
        return
    state.busy = True
    try:
        if not window.winfo_exists():
            return
        _show_owner(window)
        stage(window)
        settle(window)
    except tk.TclError:
        pass
    finally:
        state.busy = False
    _reveal(window)


def _show_owner(window: tk.Tk | tk.Toplevel) -> None:
    """A window can't be seen while the one it belongs to is hidden (a warning during start-up)."""
    owner = str(window.transient() or '') if isinstance(window, tk.Toplevel) else ''
    if owner:
        master = window.nametowidget(owner)
        if pending(master):
            _reveal(master)


def presented_at(window: tk.Misc) -> float | None:
    """When the window became visible (``time.monotonic``), for tests."""
    state = _OPENING.get(window)
    return state.shown if state is not None else None


def mode(window: tk.Misc) -> str | None:
    """How a window was kept out of sight: ``'cloak'``, ``'alpha'`` (transparent) or ``'hidden'``."""
    state = _OPENING.get(window)
    return state.mode if state is not None else None


def _rescue(window: tk.Tk | tk.Toplevel) -> None:
    """The safety timer: building the window failed, or takes far too long."""
    state = _OPENING.get(window)
    if state is None or state.shown is not None:
        return
    state.safety = None
    if state.busy:  # being arranged right now: it is about to appear, finished
        state.busy = False  # (but never wait for it twice)
        state.safety = window.after(SAFETY_MS, lambda: _rescue(window))
        return
    try:
        stage(window)
    except tk.TclError:
        pass
    _reveal(window)


def _reveal(window: tk.Tk | tk.Toplevel) -> None:
    state = _OPENING.get(window)
    if state is None or state.shown is not None:
        return
    try:
        if not window.winfo_exists():
            return
        if state.safety is not None:
            window.after_cancel(state.safety)
            state.safety = None
        state.shown = time.monotonic()
        redraw.HIDDEN.discard(window)
        redraw.calm_resize(window)  # (after every other size watcher the window has)
        if state.mode == 'cloak':
            if state.frame_theme is not None:
                state.frame_theme(window)  # the title bar matches the theme from the first frame
            # Windows may have given the window a new frame meanwhile: show the one it has now.
            compositor.uncloak(compositor.frame_handle(window) or state.handle)
        elif state.mode == 'alpha':
            window.attributes('-alpha', 1.0)
        else:
            _open(window, state)
    except tk.TclError:
        pass
