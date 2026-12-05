"""Big windows appear in one finished frame instead of assembling themselves on screen.

A window like Modelos has hundreds of pieces. Before 3.17 it became visible while it was still
being built, and for about half a second afterwards the texts re-wrapped to the real width, the
scroll areas found their size and the lists filled in: on Windows that looked like each piece
snapping into place one by one.

``prepare`` keeps a new window invisible while it is built. Where the system has window opacity
(Windows, macOS and most Linux desktops) the window is fully transparent: it already has its real
size, so every piece is laid out at its final width. Elsewhere it is simply hidden. ``present``
then lets the layout settle (a few quick passes, stopping as soon as nothing changes any more,
typically under 20 ms) and shows the finished window at once, fading in softly unless "Menos
animação" is on. A safety timer makes sure no window is ever left invisible.
"""

from __future__ import annotations

import time
import tkinter as tk
from typing import Any
from weakref import WeakKeyDictionary

FADE_MS = 140
MAX_PASSES = 6
SAFETY_MS = 2500  # a window that was never presented (an error while building) still appears

# Each prepared window: how it was kept invisible ('alpha' or 'hidden') and when it appeared.
_MODE: WeakKeyDictionary[tk.Misc, str] = WeakKeyDictionary()
_SHOWN: WeakKeyDictionary[tk.Misc, float] = WeakKeyDictionary()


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


def prepare(app: Any, window: tk.Toplevel) -> None:
    """Call right after creating the window: it stays invisible until ``present``."""
    mode = 'hidden'
    try:
        window.attributes('-alpha', 0.0)
        if float(window.attributes('-alpha')) <= 0.01:
            mode = 'alpha'
    except (tk.TclError, ValueError):
        pass
    if mode == 'hidden':
        window.withdraw()
    _MODE[window] = mode
    _SHOWN.pop(window, None)
    window.after(SAFETY_MS, lambda: _reveal(app, window, fade=False))


def settle(window: tk.Toplevel) -> int:
    """Run layout passes until nothing changes any more; returns how many were needed."""
    last: tuple[int, ...] | None = None
    for passes in range(1, MAX_PASSES + 1):
        window.update_idletasks()
        # Size events are delivered as events: run them so texts re-wrap and scroll areas fit now.
        window.update()
        if not window.winfo_exists():
            return passes
        now = _signature(window)
        if now == last:
            return passes
        last = now
    return MAX_PASSES


def present(app: Any, window: tk.Toplevel) -> None:
    """Show a window prepared with ``prepare``, laid out and complete, in a single frame."""
    try:
        if not window.winfo_exists():
            return
        if _MODE.get(window, 'alpha') == 'hidden':
            window.deiconify()
        settle(window)
    except tk.TclError:
        pass
    _reveal(app, window, fade=True)


def presented_at(window: tk.Misc) -> float | None:
    """When the window became visible (``time.monotonic``), for tests."""
    return _SHOWN.get(window)


def mode(window: tk.Misc) -> str | None:
    """How a prepared window was kept invisible: ``'alpha'`` (transparent) or ``'hidden'``."""
    return _MODE.get(window)


def _reveal(app: Any, window: tk.Toplevel, fade: bool) -> None:
    try:
        if not window.winfo_exists() or window in _SHOWN:
            return
        _SHOWN[window] = time.monotonic()
        if _MODE.get(window, 'alpha') == 'hidden':
            window.deiconify()
            return
        motion = getattr(app, 'motion', None)
        if fade and motion is not None and not motion.reduced():
            motion.tween(
                0.0,
                1.0,
                FADE_MS,
                lambda v: window.winfo_exists() and window.attributes('-alpha', v),
                done=lambda: _opaque(window),
                key=('fade', str(window)),
            )
            window.after(FADE_MS + 600, lambda: _opaque(window))  # never left see-through
        else:
            _opaque(window)
    except tk.TclError:
        pass


def _opaque(window: tk.Toplevel) -> None:
    try:
        if window.winfo_exists():
            window.attributes('-alpha', 1.0)
    except tk.TclError:
        pass
