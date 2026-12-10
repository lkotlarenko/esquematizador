"""Windows' desktop compositor (DWM): keep a window off the screen while it is really there.

A *cloaked* window is open, laid out and painted like any other, only not shown. Uncloaking it
puts the finished picture on the screen in one frame. (A fully transparent window looks alike,
but it stays "layered" for the rest of its life, which makes every later repaint slower.)
"""

from __future__ import annotations

import sys
import tkinter as tk
from typing import Any

TRANSITIONS_FORCEDISABLED = 3
CLOAK = 13
CLOAKED = 14


def _dwm() -> Any:
    if sys.platform != 'win32':
        return None
    try:
        import ctypes

        return ctypes.windll.dwmapi
    except (AttributeError, OSError):
        return None


def frame_handle(window: tk.Misc) -> int:
    """The Windows handle of a window's real frame, or 0 (elsewhere, or before Windows made it)."""
    if sys.platform != 'win32':
        return 0
    try:
        import ctypes

        get_parent = ctypes.windll.user32.GetParent
        get_parent.restype = ctypes.c_void_p
        return int(get_parent(ctypes.c_void_p(window.winfo_id())) or 0)
    except (AttributeError, OSError, ValueError, tk.TclError):
        return 0


def _set(handle: int, attribute: int, on: bool, api: Any = None) -> bool:
    api = api if api is not None else _dwm()
    if api is None or not handle:
        return False
    import ctypes

    value = ctypes.c_int(1 if on else 0)
    try:
        result = api.DwmSetWindowAttribute(
            ctypes.c_void_p(handle), attribute, ctypes.byref(value), ctypes.sizeof(value)
        )
    except (AttributeError, OSError):
        return False
    return int(result) == 0


def cloak(handle: int, api: Any = None) -> bool:
    """Keep the window off the screen (True when Windows agreed)."""
    if not _set(handle, CLOAK, True, api):
        return False
    _set(handle, TRANSITIONS_FORCEDISABLED, True, api)  # no zoom animation of an unfinished window
    return True


def uncloak(handle: int, api: Any = None) -> bool:
    """Show a cloaked window, complete, in one frame."""
    shown = _set(handle, CLOAK, False, api)
    _set(handle, TRANSITIONS_FORCEDISABLED, False, api)  # minimising and maximising animate as usual
    return shown


def cloaked(handle: int) -> bool:
    """True while Windows keeps the window off the screen (for tests)."""
    api = _dwm()
    if api is None or not handle:
        return False
    import ctypes

    value = ctypes.c_int(0)
    try:
        failed = api.DwmGetWindowAttribute(
            ctypes.c_void_p(handle), CLOAKED, ctypes.byref(value), ctypes.sizeof(value)
        )
    except (AttributeError, OSError):
        return False
    return not failed and value.value != 0
