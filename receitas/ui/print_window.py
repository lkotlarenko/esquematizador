"""The small "Imprimir" window (macOS and Linux): which printer and how many copies.

On Windows, Word's own print window is used instead (see ``system/printing.py``).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from receitas.system.printing import MAX_COPIES
from receitas.ui import feedback
from receitas.ui.modal import run_modal

if TYPE_CHECKING:
    from receitas.ui.app import App


def ask_print(app: App, names: list[str], default: str | None) -> tuple[str | None, int] | None:
    """Ask for the printer and the number of copies; None when she cancels."""
    px = app.px
    w, outer, buttons = feedback._dialog(app, 'Imprimir')
    ttk.Label(outer, text='Imprimir a receita', style='Section.TLabel').pack(anchor='w')
    ttk.Label(outer, text='Impressora', style='TLabel').pack(anchor='w', pady=(px(12), px(4)))
    printer = tk.StringVar(master=w, value=default or (names[0] if names else ''))
    picker = ttk.Combobox(
        outer, textvariable=printer, values=names, state='readonly', width=36, style='Window.TCombobox'
    )
    picker.pack(fill='x')
    ttk.Label(outer, text='Quantas cópias', style='TLabel').pack(anchor='w', pady=(px(12), px(4)))
    copies = tk.StringVar(master=w, value='1')
    count = ttk.Spinbox(outer, from_=1, to=MAX_COPIES, textvariable=copies, width=5, justify='center')
    count.pack(anchor='w')
    result: dict[str, tuple[str | None, int] | None] = {'value': None}

    def done(ok: bool) -> None:
        if ok:
            try:
                n = max(1, min(MAX_COPIES, int(copies.get())))
            except ValueError:
                n = 1
            result['value'] = (printer.get() or None, n)
        w.destroy()

    ttk.Button(buttons, text='Imprimir', style='Primary.TButton', command=lambda: done(True)).pack(
        side='right', padx=(px(8), 0)
    )
    ttk.Button(buttons, text='Cancelar', style='Ghost.TButton', command=lambda: done(False)).pack(
        side='right'
    )
    w.bind('<Return>', lambda e: done(True))
    w.bind('<Escape>', lambda e: done(False))
    w.protocol('WM_DELETE_WINDOW', lambda: done(False))
    feedback._show_centered(app, w)
    run_modal(app, w, focus=picker)
    return result['value']
