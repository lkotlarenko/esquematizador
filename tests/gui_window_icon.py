"""The real app icon on the main window and on dialogs.

On Windows (CI runs this natively) every window must carry the multi-size .ico in its titlebar:
Tk's default icon for new windows, the icon on each window, and the small/large icons Windows
itself reports (WM_GETICON). Elsewhere the picture icon is set and the Windows-only work is skipped.
"""

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.ui.app import App


def settle(root, n=20):
    for _ in range(n):
        root.update()
        time.sleep(0.01)


def windows_icons(window):
    import ctypes

    hwnd = int(window.wm_frame(), 16)
    send = ctypes.windll.user32.SendMessageW
    return send(hwnd, 0x7F, 0, 0), send(hwnd, 0x7F, 1, 0)  # WM_GETICON small, big


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        settle(root)
        assert [i.width() for i in a.window_icons] == [256, 64, 48, 32, 24, 16]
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
            for window in (root, *dialogs):
                small, big = windows_icons(window)
                assert small and big, (str(window), small, big)
                assert getattr(window, '_icon_done', False), str(window)
        else:
            assert a.icon_path is None
        for w in dialogs:
            w.destroy()
        a.close()
    print('Window icon: main window and every dialog carry the app icon OK')


if __name__ == '__main__':
    main()
