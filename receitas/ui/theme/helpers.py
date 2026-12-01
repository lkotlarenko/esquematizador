"""Window helpers: keyboard shortcuts (Ctrl, and ⌘ on a Mac) and making a window modal safely."""

from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Callable
from typing import Literal

# Keyboard shortcuts: Ctrl everywhere, and also ⌘ (Command) on a Mac, where people expect it.
SHORTCUT_MODIFIERS = ('Control', 'Command') if sys.platform == 'darwin' else ('Control',)


def bind_shortcut(
    widget: tk.Misc, key: str, handler: Callable[[tk.Event], object], add: Literal['', '+'] | None = None
) -> None:
    """Bind Ctrl+key (and ⌘+key on macOS). ``key`` is a Tk key name such as 'f' or 'plus'."""
    for modifier in SHORTCUT_MODIFIERS:
        widget.bind(f'<{modifier}-{key}>', handler, add=add)


def safe_grab(window: tk.Misc, tries: int = 20) -> None:
    """Make a window modal once it is on screen (a grab before that fails with "not viewable")."""
    try:
        if window.winfo_exists():
            window.grab_set()
    except tk.TclError:
        if tries and window.winfo_exists():
            window.after(50, lambda: safe_grab(window, tries - 1))
