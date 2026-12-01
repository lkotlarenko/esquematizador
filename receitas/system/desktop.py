"""Small bridges to the operating system: open files, folders and web pages; Windows DPI awareness."""

import os
import subprocess
import sys
from pathlib import PurePath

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
