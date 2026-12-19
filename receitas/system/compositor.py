"""Windows' desktop compositor (DWM): keep a window off the screen while it is really there,
and draw its title bar dark for the dark theme.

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
DARK_MODE = 20  # DWMWA_USE_IMMERSIVE_DARK_MODE (Windows 10 20H1 and later, Windows 11)
DARK_MODE_BEFORE_20H1 = 19  # the same, under its earlier number (Windows 10 1809 to 1909)
FRAME_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # SWP_NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED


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


def dark_frame(handle: int, on: bool, api: Any = None) -> bool:
    """A dark title bar (and frame) for a window of the dark theme; light again when ``on`` is False.

    Windows draws the title bar itself, white by default, even over a dark window. True when
    Windows agreed (False elsewhere, or on Windows versions without dark title bars).
    """
    if _set(handle, DARK_MODE, on, api):
        return True
    return _set(handle, DARK_MODE_BEFORE_20H1, on, api)


def repaint_frame(handle: int, user32: Any = None) -> bool:
    """Have Windows draw the title bar again now (after switching it while the window is visible)."""
    if user32 is None:
        if sys.platform != 'win32' or not handle:
            return False
        try:
            import ctypes

            user32 = ctypes.windll.user32
        except (AttributeError, OSError):
            return False
    try:
        import ctypes

        return bool(user32.SetWindowPos(ctypes.c_void_p(handle), None, 0, 0, 0, 0, FRAME_FLAGS))
    except (AttributeError, OSError):
        return False


def dark_frame_on(handle: int) -> bool:
    """True when Windows draws this window's title bar dark (for tests)."""
    return _get(handle, DARK_MODE)


def _get(handle: int, attribute: int) -> bool:
    api = _dwm()
    if api is None or not handle:
        return False
    import ctypes

    value = ctypes.c_int(0)
    try:
        failed = api.DwmGetWindowAttribute(
            ctypes.c_void_p(handle), attribute, ctypes.byref(value), ctypes.sizeof(value)
        )
    except (AttributeError, OSError):
        return False
    return not failed and value.value != 0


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
