"""The main window opens where she left it, at the size she left it (always fully on the screen)."""

from __future__ import annotations

import re
import tkinter as tk

GEOMETRY = re.compile(r'^(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)$')
ZOOMED = 'zoomed'


def clamp(text: str, screen_w: int, screen_h: int, min_w: int, min_h: int) -> str | None:
    """A saved ``WxH+X+Y`` made to fit the screen now (it may be smaller than last time), or None."""
    match = GEOMETRY.match(text.strip())
    if not match:
        return None
    w, h = int(match.group(1)), int(match.group(2))
    x, y = (int(g.lstrip('+')) for g in (match.group(3), match.group(4)))  # Tk writes '+-400'
    w = max(min_w, min(w, screen_w))
    h = max(min_h, min(h, screen_h - 40))  # room for the taskbar
    x = max(0, min(x, screen_w - w))
    y = max(0, min(y, screen_h - h - 40))
    return f'{w}x{h}+{x}+{y}'


def current(root: tk.Misc) -> str:
    """What to remember: ``'zoomed'`` for a maximised window, else its size and place."""
    try:
        if root.state() == 'zoomed':  # type: ignore[attr-defined]
            return ZOOMED
        try:
            if root.attributes('-zoomed'):  # type: ignore[attr-defined]  # Linux
                return ZOOMED
        except tk.TclError:
            pass
        if root.state() != 'normal':  # type: ignore[attr-defined]
            return ''  # minimised: keep what was saved before
        return str(root.wm_geometry())  # type: ignore[attr-defined]
    except tk.TclError:
        return ''


def apply(root: tk.Misc, saved: str, min_w: int, min_h: int) -> bool:
    """Put the window back; False when there was nothing usable to restore."""
    if saved == ZOOMED:
        try:
            root.state('zoomed')  # type: ignore[attr-defined]  # Windows and macOS
            return True
        except tk.TclError:
            try:
                root.attributes('-zoomed', True)  # type: ignore[attr-defined]  # Linux
                return True
            except tk.TclError:
                return False
    fitted = clamp(saved, root.winfo_screenwidth(), root.winfo_screenheight(), min_w, min_h)
    if fitted is None:
        return False
    root.geometry(fitted)  # type: ignore[attr-defined]
    return True
