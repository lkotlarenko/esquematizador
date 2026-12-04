"""The small builders every Settings page uses (titles, notes, fields, switches, choices)."""

import os
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from typing import Any

from receitas.ui.theme.widgets import SPACE


def form_helpers(app: Any, w: Any, wrap: Any, vals: Any) -> Any:
    """The small builders every tab uses (titles, notes, text fields, switches, choices)."""
    px = app.px

    def heading(parent: Any, title: Any, detail: Any = None, top: Any = SPACE['xl']) -> None:
        """A section title (and a line about it); gaps come from the spacing scale."""
        ttk.Label(parent, text=title, style='CardTitle.TLabel').pack(anchor='w', pady=(px(top), px(2)))
        if detail:
            ttk.Label(parent, text=detail, style='CardSub.TLabel', wraplength=wrap, justify='left').pack(
                anchor='w', pady=(0, app.space('sm'))
            )

    def note(parent: Any, text: Any) -> None:
        ttk.Label(parent, text=text, style='CardSmall.TLabel', wraplength=wrap, justify='left').pack(
            anchor='w', pady=(px(4), px(4))
        )

    def field(
        parent: Any,
        key: Any,
        label: Any,
        chooser: Any = None,
        secret: Any = False,
        initial: Any = None,
        hint: Any = None,
    ) -> Any:
        ttk.Label(parent, text=label, style='Card.TLabel').pack(anchor='w', pady=(px(12), px(4)))
        row = ttk.Frame(parent, style='Surface.TFrame')
        row.pack(fill='x')
        v = tk.StringVar(value=app.settings.get(key, '') if initial is None else initial)
        vals[key] = v
        entry = ttk.Entry(row, textvariable=v, show='•' if secret else '', style='Card.TEntry')
        entry.pack(side='left', fill='x', expand=True)
        if secret:
            shown = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                row,
                text='Mostrar',
                variable=shown,
                style='CardSwitch.TCheckbutton',
                command=lambda: entry.configure(show='' if shown.get() else '•'),
            ).pack(side='right', padx=(px(10), 0))
            if os.getenv(key):
                entry.configure(state='readonly')
                note(
                    parent,
                    'Esta chave foi definida por quem instalou o programa e não pode ser mudada aqui.',
                )
        if chooser:
            ttk.Button(
                row,
                style='Card.TButton',
                text='Escolher…',
                command=lambda: (lambda p: v.set(p) if p else None)(chooser()),
            ).pack(side='right', padx=(px(8), 0))
        if hint:
            note(parent, hint)
        return v

    def switch(parent: Any, key: Any, label: Any, hint: Any = None) -> Any:
        v = tk.BooleanVar(value=app.settings[key])
        vals[key] = v
        ttk.Checkbutton(parent, text='  ' + label, variable=v, style='CardSwitch.TCheckbutton').pack(
            anchor='w', pady=(px(6), 0)
        )
        if hint:
            ttk.Label(
                parent, text=hint, style='CardSmall.TLabel', wraplength=wrap - px(52), justify='left'
            ).pack(anchor='w', padx=(px(52), 0))
        return v

    def choice(parent: Any, key: Any, options: Any, initial: Any = None) -> Any:
        v = tk.StringVar(value=app.settings.get(key) if initial is None else initial)
        vals[key] = v
        for value, label in options:
            ttk.Radiobutton(parent, text=label, value=value, variable=v, style='Card.TRadiobutton').pack(
                anchor='w', pady=px(3)
            )
        return v

    return SimpleNamespace(
        heading=heading, note=note, field=field, switch=switch, choice=choice, window=w, wrap=wrap, vals=vals
    )
