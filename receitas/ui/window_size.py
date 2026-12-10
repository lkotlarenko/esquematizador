"""The main window opens where she left it, at the size she left it (always fully on the screen)."""

from __future__ import annotations

import re
import tkinter as tk

from receitas.ui import present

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


def current(root: tk.Tk | tk.Toplevel) -> str:
    """What to remember: ``'zoomed'`` for a maximised window, else its size and place."""
    try:
        if root.state() == 'zoomed':
            return ZOOMED
        try:
            if root.attributes('-zoomed'):  # Linux
                return ZOOMED
        except tk.TclError:
            pass
        if root.state() != 'normal':
            return ''  # minimised: keep what was saved before
        return str(root.wm_geometry())
    except tk.TclError:
        return ''


def centre(
    window: tk.Tk | tk.Toplevel,
    over: tk.Tk | tk.Toplevel,
    width: int | None = None,
    height: int | None = None,
) -> None:
    """Put a window over the one it was opened from, whole on the screen; its size too when given."""
    try:
        if width is None or height is None:
            window.update_idletasks()  # its content decides how big it is
        w = width if width is not None else window.winfo_reqwidth()
        h = height if height is not None else window.winfo_reqheight()
        screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
        if over.winfo_viewable():
            left, top, room_w, room_h = (
                over.winfo_rootx(),
                over.winfo_rooty(),
                over.winfo_width(),
                over.winfo_height(),
            )
        else:
            left, top, room_w, room_h = 0, 0, screen_w, screen_h
        x = left + (room_w - w) // 2
        y = top + max(0, (room_h - h) // 3)
        # On the main screen it never sticks out; on a second one, the other window shows the way.
        if 0 <= left + room_w // 2 <= screen_w:
            x = max(0, min(x, screen_w - w))
        if 0 <= top + room_h // 2 <= screen_h:
            y = max(0, min(y, screen_h - h - 80))  # its title bar and the taskbar
        size = f'{w}x{h}' if width is not None and height is not None else ''
        window.geometry(f'{size}+{x}+{y}')
    except tk.TclError:
        pass


def apply(root: tk.Tk | tk.Toplevel, saved: str, min_w: int, min_h: int) -> bool:
    """Put the window back; False when there was nothing usable to restore."""
    if saved == ZOOMED:
        if present.pending(root):  # still out of sight: it opens maximised, with no step in between
            present.maximise(root)
            return True
        try:
            root.state('zoomed')  # Windows and macOS
            return True
        except tk.TclError:
            try:
                root.attributes('-zoomed', True)  # Linux
                return True
            except tk.TclError:
                return False
    fitted = clamp(saved, root.winfo_screenwidth(), root.winfo_screenheight(), min_w, min_h)
    if fitted is None:
        return False
    root.geometry(fitted)
    return True
