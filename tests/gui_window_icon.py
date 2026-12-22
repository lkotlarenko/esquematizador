"""The real app icon on the main window and on dialogs.

On Windows (CI runs this natively) every window must carry it: the small and large icons Windows
itself reports (WM_GETICON) are measured and looked at, and must have exactly the sizes the screen
uses (nothing stretched) and the colours of the theme, also after switching it with windows open.
Elsewhere the picture icon is set and the Windows-only work is skipped.
"""

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui import app_icon
from receitas.ui.app import App


def settle(root, n=20):
    for _ in range(n):
        root.update()
        time.sleep(0.01)


def windows_icons(window):
    """What Windows shows for this window: (width, colour of the icon's side) of the small and big icons."""
    import ctypes
    from ctypes import wintypes

    user32, gdi32 = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
    for call in (user32.GetDC, gdi32.CreateCompatibleDC, gdi32.CreateCompatibleBitmap, gdi32.SelectObject):
        call.restype = ctypes.c_void_p
    user32.SendMessageW.restype = ctypes.c_void_p
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

    class IconInfo(ctypes.Structure):
        _fields_ = [
            ('icon', wintypes.BOOL),
            ('x', wintypes.DWORD),
            ('y', wintypes.DWORD),
            ('mask', ctypes.c_void_p),
            ('color', ctypes.c_void_p),
        ]

    class Bitmap(ctypes.Structure):
        _fields_ = [(n, wintypes.LONG) for n in ('type', 'width', 'height', 'line')] + [
            ('planes', wintypes.WORD),
            ('depth', wintypes.WORD),
            ('bits', ctypes.c_void_p),
        ]

    found = []
    for which in (0, 1):  # WM_GETICON small, big
        handle = ctypes.c_void_p(user32.SendMessageW(int(window.wm_frame(), 16), 0x7F, which, 0))
        assert handle.value, (str(window), which)
        info, bitmap = IconInfo(), Bitmap()
        assert user32.GetIconInfo(handle, ctypes.byref(info))
        gdi32.GetObjectW(ctypes.c_void_p(info.color), ctypes.sizeof(bitmap), ctypes.byref(bitmap))
        side = bitmap.width
        screen = ctypes.c_void_p(user32.GetDC(None))
        page = ctypes.c_void_p(gdi32.CreateCompatibleDC(screen))
        paper = ctypes.c_void_p(gdi32.CreateCompatibleBitmap(screen, side, side))
        gdi32.SelectObject(page, paper)
        assert user32.DrawIconEx(page, 0, 0, handle, side, side, 0, None, 3)
        value = gdi32.GetPixel(page, 1, side // 2)  # beside the card
        found.append((side, f'#{value & 255:02x}{value >> 8 & 255:02x}{value >> 16 & 255:02x}'))
    return found


def check_windows(a, windows):
    import ctypes

    metric = ctypes.windll.user32.GetSystemMetrics
    expected = [(metric(49), a.colors['accent']), (metric(11), a.colors['accent'])]
    for window in windows:
        assert windows_icons(window) == expected, (str(window), windows_icons(window), expected)


def side_color(photo):
    return '#{:02x}{:02x}{:02x}'.format(*photo.tk.call(str(photo), 'get', 2, photo.height() // 2)[:3])


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        settle(root)
        sizes = [i.width() for i in a.window_icons]
        assert sizes == [256] if sys.platform == 'darwin' else sizes[-5:] == [64, 48, 32, 24, 16], sizes
        assert sum(s * s for s in sizes[-5:]) < 70_000  # small pictures only
        assert a.app_logo(40).width() == a.px(40) and a.app_logo(40) is a.app_logo(40)
        dialogs = []
        a.about()
        dialogs.append(a.about_dialog)
        a.settings_window('routine')
        dialogs.append(a.settings_dialog)
        plain = tk.Toplevel(root)  # any future window too
        dialogs.append(plain)
        settle(root, 30)
        if sys.platform == 'win32':
            assert a.icon_path is not None and a.icon_path.name == 'Receitas.ico', a.icon_path
            check_windows(a, (root, *dialogs))
        else:
            assert a.icon_path is None

        # Another theme with windows open: the same pictures, in its colours, everywhere at once.
        logo = a.app_logo(42)
        assert str(a.header_logo.cget('image')) in (str(logo), f"('{logo}',)")
        for dark, contrast in ((True, False), (False, True), (False, False)):
            a.settings.update(theme='dark' if dark else 'light', high_contrast=contrast)
            a.style()
            settle(root, 5)
            accent = a.colors['accent']
            assert a.app_logo(42) is logo and side_color(logo) == accent, (side_color(logo), accent)
            if sys.platform == 'win32':
                check_windows(a, (root, *dialogs))
            elif sys.platform != 'darwin':
                colors = [side_color(photo) for photo in a.window_icons]
                assert colors == [accent] * len(colors), (colors, accent)
        with patch.object(app_icon, 'picture', side_effect=AssertionError('drawn again')):
            a.settings['font_size'] = 14
            a.style()  # bigger letters, same colours: nothing is drawn again
        for w in dialogs:
            w.destroy()
        a.close()
    print('Window icon: every window carries it, at the right sizes and in the colours of the theme OK')


if __name__ == '__main__':
    main()
