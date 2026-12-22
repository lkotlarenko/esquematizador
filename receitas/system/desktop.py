"""Small bridges to the operating system: open files, folders and web pages; Windows DPI awareness."""

import os
import struct
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePath

# Windows taskbar identity; the installer gives its shortcuts the same ID.
APP_ID = 'EsquematizadorReceitas.Desktop'


def open_path(path: str | PurePath) -> None:
    """Open a file or folder with the program the computer uses for it."""
    if sys.platform == 'win32':
        os.startfile(str(path))
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', str(path)])
    else:
        subprocess.Popen(['xdg-open', str(path)])


def open_url(url: str) -> bool:
    """Open a web page in the default browser. False when no browser could be opened."""
    import webbrowser

    try:
        return bool(webbrowser.open(url))
    except (OSError, webbrowser.Error):
        return False


# Windows process DPI awareness values (shcore.PROCESS_DPI_AWARENESS).
DPI_UNAWARE, DPI_SYSTEM_AWARE, DPI_PER_MONITOR = 0, 1, 2


def enable_dpi_awareness(platform: str | None = None) -> int | None:
    """Tell Windows the app draws itself at the real display scale (sharp text at 125 %/150 %).

    Without it Windows stretches a 100 % picture of the window (blurry) and Tk reports 96 dpi, so
    the app's scaled layouts never apply. System-aware is used (Tk 8.6 doesn't redraw itself when
    moved between monitors with different scales). Must run before the first Tk window. The
    installer's manifest declares the same thing; calling it again is harmless.
    Returns the awareness now in effect (``DPI_*``), or None outside Windows.
    """
    if (platform or sys.platform) != 'win32':
        return None
    if sys.platform != 'win32':  # asked to act as Windows elsewhere: nothing to call
        return DPI_UNAWARE
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(DPI_SYSTEM_AWARE)  # Windows 8.1+
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # Windows 7
        except (AttributeError, OSError):
            return DPI_UNAWARE
    return dpi_awareness()


def dpi_awareness() -> int | None:
    """The current process DPI awareness on Windows (``DPI_*``), or None elsewhere."""
    if sys.platform != 'win32':
        return None
    import ctypes

    value = ctypes.c_int(-1)
    try:
        ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(value))
    except (AttributeError, OSError):
        try:
            return DPI_SYSTEM_AWARE if ctypes.windll.user32.IsProcessDPIAware() else DPI_UNAWARE
        except (AttributeError, OSError):
            return DPI_UNAWARE
    return value.value


ICON_NAME = 'Receitas.ico'


def icon_file(frozen_root: str | None = None, executable: str | None = None) -> Path | None:
    """The app's multi-size ``.ico`` (16–256 px), from the source files or the installed app.

    Looked for inside the ``receitas`` package (source files, and ``_internal/receitas`` in the
    installed app), in PyInstaller's unpack folder, and next to the program itself.
    """
    candidates = [Path(__file__).resolve().parents[1] / ICON_NAME]
    root = frozen_root if frozen_root is not None else getattr(sys, '_MEIPASS', None)
    if root:
        candidates.append(Path(root) / 'receitas' / ICON_NAME)
    exe = Path(executable or sys.executable).resolve().parent
    candidates += [exe / '_internal' / 'receitas' / ICON_NAME, exe / ICON_NAME]
    return next((p for p in candidates if p.is_file()), None)


_ICONS: dict[tuple[str, int], int] = {}  # icons already made, by look and size


def icon_bits(size: int, pixels: bytes) -> bytes:
    """A picture as Windows wants an icon's: a small header, the pixels (blue, green, red and
    see-through, from the bottom line up) and an empty mask, which such pixels make unnecessary."""
    header = struct.pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + pixels + bytes((size + 31) // 32 * 4 * size)


def set_windows_icon(hwnd: int, look: str, draw: Callable[[int], bytes]) -> bool:
    """Give one Windows window its titlebar and taskbar icons at the screen's real sizes.

    ``draw(size)`` returns the picture's pixels (see ``icon_bits``) and is asked for exactly the sizes
    this screen uses, 20 and 40 at 125 % or 24 and 48 at 150 %, so Windows never stretches one.
    ``look`` names the colours: each look is drawn once and shared by every window. False outside
    Windows or when Windows refuses (the icon Tk set stays).
    """
    if sys.platform != 'win32' or not hwnd:
        return False
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32')  # its own copy: the types below are for these calls only
    make = user32.CreateIconFromResourceEx
    make.restype = wintypes.HICON
    make.argtypes = [
        ctypes.c_char_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]  # fmt: skip
    send = user32.SendMessageW
    send.restype = ctypes.c_ssize_t
    send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    wm_seticon, version = 0x80, 0x00030000
    done = False
    for which, metric in ((0, 49), (1, 11)):  # ICON_SMALL/SM_CXSMICON, ICON_BIG/SM_CXICON
        size = user32.GetSystemMetrics(metric)
        handle = _ICONS.get((look, size))
        if handle is None:
            bits = icon_bits(size, draw(size))
            handle = _ICONS[look, size] = make(bits, len(bits), True, version, size, size, 0) or 0
        if handle:
            send(hwnd, wm_seticon, which, handle)
            done = True
    return done


def flash_taskbar(hwnd: int, count: int = 3) -> bool:
    """Make the app's taskbar button blink until she comes back to it (Windows' ``FlashWindowEx``).

    Used when a long search finishes while she is in another program. False outside Windows.
    """
    if sys.platform != 'win32' or not hwnd:
        return False
    import ctypes
    from ctypes import wintypes

    class FlashInfo(ctypes.Structure):
        _fields_ = [
            ('cbSize', wintypes.UINT),
            ('hwnd', wintypes.HWND),
            ('dwFlags', wintypes.DWORD),
            ('uCount', wintypes.UINT),
            ('dwTimeout', wintypes.DWORD),
        ]

    flash_all, until_foreground = 0x3, 0xC  # FLASHW_ALL, FLASHW_TIMERNOFG
    info = FlashInfo(ctypes.sizeof(FlashInfo), hwnd, flash_all | until_foreground, count, 0)
    ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    return True


def print_file(path: str | PurePath) -> bool:
    """Send a document straight to the printer where the system can (Windows: Word's own 'print').

    Returns False when this computer can't print a Word document directly (then the caller opens
    it so she can use Arquivo → Imprimir).
    """
    if sys.platform == 'win32':
        os.startfile(str(path), 'print')
        return True
    return False
