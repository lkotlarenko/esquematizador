"""Small bridges to the operating system: open files, folders and web pages; Windows DPI awareness."""

import os
import subprocess
import sys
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


_ICONS: dict[tuple[str, int, int], int] = {}  # icons already loaded, by file and size


def set_windows_icon(hwnd: int, ico: str | Path) -> bool:
    """Give one Windows window its titlebar and taskbar icons at the screen's real sizes.

    Tk's own icon call picks one size and lets Windows stretch it; loading the ``.ico`` at the
    system's small and large icon sizes keeps it sharp at 125 % and 150 %. False outside Windows
    or when Windows refuses (the icon Tk set stays).
    """
    if sys.platform != 'win32' or not hwnd:
        return False
    import ctypes

    user32 = ctypes.windll.user32
    image_icon, load_from_file, wm_seticon = 1, 0x10, 0x80
    done = False
    for which, metric_x, metric_y in ((0, 49, 50), (1, 11, 12)):  # ICON_SMALL/SM_CXSMICON, ICON_BIG/SM_CXICON
        size = (user32.GetSystemMetrics(metric_x), user32.GetSystemMetrics(metric_y))
        key = (str(ico), *size)
        handle = _ICONS.get(key)
        if handle is None:  # read from the disk once, and shared by every window
            handle = _ICONS[key] = user32.LoadImageW(None, str(ico), image_icon, *size, load_from_file)
        if handle:
            user32.SendMessageW(hwnd, wm_seticon, which, handle)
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
        os.startfile(str(path), 'print')  # type: ignore[attr-defined]
        return True
    return False
