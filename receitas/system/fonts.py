"""Windows' symbols and emojis, made ready while nobody is waiting for them.

The interface's letters (Segoe UI) don't include ✓ or the emojis of the videos' titles. The first
time one is shown, Tk opens every font of the computer to find one that does: up to a second in
which nothing responds. ``open_all`` opens them all beforehand, in another thread (the slow part
is the disk), and ``idle_seconds`` tells when nobody is using the computer, the moment for Tk to
do its own search.
"""

from __future__ import annotations

import sys

SYMBOLS = ('✓', '💜')  # one ordinary symbol and one emoji: Tk searches for each kind once


def idle_seconds() -> float:
    """How long ago the mouse or the keyboard was last used (Windows; elsewhere 0)."""
    if sys.platform != 'win32':
        return 0.0
    try:
        import ctypes
        from ctypes import wintypes

        class LastInput(ctypes.Structure):
            _fields_ = [('size', wintypes.UINT), ('time', wintypes.DWORD)]

        info = LastInput(ctypes.sizeof(LastInput), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return float((now - info.time) & 0xFFFFFFFF) / 1000
    except (AttributeError, OSError):
        return 0.0


def open_all(families: list[str]) -> int:
    """Open each font once, so that it is in memory afterwards; returns how many (Windows only)."""
    if sys.platform != 'win32':
        return 0
    import ctypes
    from ctypes import wintypes

    gdi = ctypes.WinDLL('gdi32')  # our own copy: the types below don't reach other users of it
    gdi.CreateCompatibleDC.restype = wintypes.HDC
    gdi.CreateCompatibleDC.argtypes = (wintypes.HDC,)
    gdi.CreateFontW.restype = wintypes.HFONT
    gdi.CreateFontW.argtypes = (ctypes.c_int,) * 5 + (wintypes.DWORD,) * 8 + (wintypes.LPCWSTR,)
    gdi.SelectObject.restype = wintypes.HGDIOBJ
    gdi.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
    gdi.GetFontData.argtypes = (
        wintypes.HDC,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    gdi.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
    gdi.DeleteDC.argtypes = (wintypes.HDC,)
    characters = int.from_bytes(b'cmap', 'little')  # the part that says which letters a font has
    dc = gdi.CreateCompatibleDC(None)
    if not dc:
        return 0
    opened = 0
    buffer = ctypes.create_string_buffer(1 << 16)
    try:
        for family in families:
            font = gdi.CreateFontW(-16, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, family[:31])
            if not font:
                continue
            previous = gdi.SelectObject(dc, font)
            gdi.GetFontData(dc, characters, 0, buffer, len(buffer))
            gdi.SelectObject(dc, previous)
            gdi.DeleteObject(font)
            opened += 1
    finally:
        gdi.DeleteDC(dc)
    return opened
