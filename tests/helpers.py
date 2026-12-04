"""Shared test helpers."""

from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def patch_ui_writes(*args, **kwargs):
    """Patch history writes in both the main window and the background workers."""
    with (
        patch('receitas.ui.history.atomic_json', *args, **kwargs) as mock,
        patch('receitas.ui.workers.batch.atomic_json', mock),
    ):
        yield mock


# --- GUI helpers (shared by tests/gui_*.py) ---------------------------------------------------


def descendants(widget):
    """Every widget inside ``widget``, depth first."""
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def labels(window):
    """The text of every label in ``window`` (text or text variable)."""
    from tkinter import ttk

    out = []
    for widget in descendants(window):
        if isinstance(widget, ttk.Label):
            var = str(widget.cget('textvariable'))
            out.append(widget.getvar(var) if var else str(widget.cget('text')))
    return out


def button(window, text):
    """The first ttk button in ``window`` showing ``text``."""
    from tkinter import ttk

    return next(x for x in descendants(window) if isinstance(x, ttk.Button) and x.cget('text') == text)


def check_button(window, text):
    """The first check box / switch in ``window`` whose label is ``text``."""
    from tkinter import ttk

    return next(
        x for x in descendants(window) if isinstance(x, ttk.Checkbutton) and switch_text(x).strip() == text
    )


def switch_text(widget):
    """A switch's words: on the switch itself, or (Configurações) in the label beside it."""
    label = getattr(widget, 'label', None)
    return str(label.cget('text')) if label is not None else str(widget.cget('text'))
