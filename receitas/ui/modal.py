"""Modal windows that hand control back properly.

A question opened from another dialog (for example from the template editor) must sit on top of
that dialog, and when it closes the keyboard focus and the "modal grab" must return to it, not
to the main window. Before this helper each caller re-grabbed by hand, and one forgotten call
left her typing into the wrong window.
"""

from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from receitas.ui.app import App


def owner(app: App) -> tk.Tk | tk.Toplevel:
    """The window a new dialog belongs to: the one currently holding the modal grab, else the main window."""
    try:
        current = app.root.grab_current()
    except (tk.TclError, KeyError):
        current = None
    if current is not None:
        try:
            if current.winfo_exists():
                return current.winfo_toplevel()
        except tk.TclError:
            pass
    return app.root


def _focused(app: App) -> tk.Misc | None:
    try:
        return app.root.focus_get()
    except (tk.TclError, KeyError):  # e.g. focus inside a combobox popdown
        return None


def belong_to(window: tk.Toplevel, master: tk.Tk | tk.Toplevel) -> None:
    """Keep ``window`` above ``master``. Call it before the window is shown.

    Windows builds a whole new frame when a window changes owner, so doing it to a visible window
    makes it blink; asking again for the owner it already has does nothing.
    """
    try:
        if str(window.transient()) != str(master):
            window.transient(master)
    except tk.TclError:
        pass


def run_modal(app: App, window: tk.Toplevel, focus: tk.Misc | None = None) -> None:
    """Show ``window`` as modal and wait until it closes; then give grab and focus back."""
    previous_grab = owner(app)
    previous_focus = _focused(app)
    belong_to(window, previous_grab)
    if focus is not None:
        focus.focus_set()
    try:
        window.grab_set()
    except tk.TclError:  # not viewable yet on some window managers
        window.after(50, lambda: _grab_later(window))
    app.root.wait_window(window)
    restore(previous_grab, previous_focus, app.root)


def _grab_later(window: tk.Toplevel, tries: int = 20) -> None:
    try:
        if window.winfo_exists():
            window.grab_set()
    except tk.TclError:
        if tries:
            window.after(50, lambda: _grab_later(window, tries - 1))


def restore(previous_grab: tk.Misc | None, previous_focus: tk.Misc | None, root: tk.Misc) -> None:
    """Return the grab to the window that had it (if it's still there) and the focus to its widget."""
    try:
        if previous_grab is not None and previous_grab is not root and previous_grab.winfo_exists():
            previous_grab.grab_set()
    except tk.TclError:
        pass
    try:
        if previous_focus is not None and previous_focus.winfo_exists():
            previous_focus.focus_set()
        elif previous_grab is not None and previous_grab.winfo_exists():
            previous_grab.focus_set()
    except tk.TclError:
        pass
