"""The small builders every Settings page uses (titles, notes, fields, switches, choices)."""

import os
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from typing import Any

from receitas.ui.guide import topic
from receitas.ui.helptip import HelpTip
from receitas.ui.theme.widgets import SPACE


class SettingsPage(ttk.Frame):
    """One section's scrolling content; the texts inside wrap to its width (``rewrap``)."""


class WordedSwitch(ttk.Checkbutton):
    """A switch whose words sit in a label beside it (tests and screen readers find them there)."""

    label: ttk.Label | None = None


class WordedChoice(ttk.Radiobutton):
    """An option whose words sit in a label beside it."""

    label: ttk.Label | None = None


class SwitchVar(tk.BooleanVar):
    """A switch's value that also knows its switch, so a page can enable or disable it."""

    widget: WordedSwitch | None = None


class ChoiceVar(tk.StringVar):
    """A choice's value that remembers what it was when the window opened."""

    initial: str = ''


def form_helpers(app: Any, w: Any, wrap: Any, vals: Any) -> Any:
    """The small builders every tab uses (titles, notes, text fields, switches, choices).

    Every text wraps to the page's real width (``rewrap``, called when a page changes size), so
    nothing is cut off at the right, whatever the window size or text size."""
    px = app.px
    wrapping: list[tuple[Any, Any, int]] = []  # (label, page, room taken on its left)

    def wraps(label: Any, parent: Any, indent: int = 0) -> Any:
        page = parent
        while page is not None and not isinstance(page, SettingsPage):
            page = page.master
        wrapping.append((label, page, indent))
        label.configure(wraplength=max(px(200), helpers.wrap - indent))
        return label

    def rewrap(page: Any, width: int) -> None:
        """Re-wrap a page's texts to its width (called by the window when a page is resized)."""
        room = width - px(60)  # the page's own padding on both sides
        for label, owner, indent in wrapping:
            if owner is page:
                try:
                    label.configure(wraplength=max(px(160), room - indent))
                except tk.TclError:
                    pass

    def heading(parent: Any, title: Any, detail: Any = None, top: Any = SPACE['xl'], tip: Any = None) -> None:
        """A group title (and a line about it), with a thin line above it to separate the groups.

        ``tip`` is ``(text, topic title)``: a "?" beside the title with a short explanation."""
        if top:
            tk.Frame(parent, height=1, bg=app.colors['border']).pack(fill='x', pady=(px(top), 0))
        row = ttk.Frame(parent, style='Surface.TFrame')
        row.pack(anchor='w', fill='x', pady=(px(SPACE['lg']) if top else 0, px(2)))
        ttk.Label(row, text=title, style='CardTitle.TLabel').pack(side='left')
        if tip:
            HelpTip(app, row, tip[0], title=title, topic=topic(tip[1]), on_card=True).pack(
                side='left', padx=(px(4), 0)
            )
        if detail:
            wraps(ttk.Label(parent, text=detail, style='CardSub.TLabel', justify='left'), parent).pack(
                anchor='w', pady=(0, app.space('sm'))
            )

    def note(parent: Any, text: Any) -> None:
        wraps(ttk.Label(parent, text=text, style='CardSmall.TLabel', justify='left'), parent).pack(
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
        wraps(ttk.Label(parent, text=label, style='Card.TLabel', justify='left'), parent).pack(
            anchor='w', pady=(px(12), px(4))
        )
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
                    'Este código foi colocado por quem instalou o programa e não pode ser mudado aqui.',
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
        """A switch with its text beside it (the text wraps, and clicking it flips the switch too)."""
        v = SwitchVar(value=app.settings[key])
        vals[key] = v
        row = ttk.Frame(parent, style='Surface.TFrame')
        row.pack(fill='x', pady=(px(10), 0))
        toggle = WordedSwitch(row, variable=v, style='CardSwitch.TCheckbutton')
        toggle.pack(side='left', anchor='n')
        text = wraps(
            ttk.Label(row, text=label, style='Card.TLabel', justify='left', cursor='hand2'), parent, px(52)
        )
        text.pack(side='left', anchor='w', fill='x', expand=True, padx=(px(8), 0))

        def flip(_event: Any = None) -> None:
            if str(toggle.cget('state')) != 'disabled':
                toggle.invoke()

        text.bind('<Button-1>', flip)
        toggle.label = text
        v.widget = toggle
        if hint:
            wraps(
                ttk.Label(parent, text=hint, style='CardSmall.TLabel', justify='left'), parent, px(52)
            ).pack(anchor='w', padx=(px(52), 0), pady=(px(2), 0))
        return v

    def choice(parent: Any, key: Any, options: Any, initial: Any = None) -> Any:
        """Options to pick one of (each text wraps, and clicking it picks the option too)."""
        v = tk.StringVar(value=app.settings.get(key) if initial is None else initial)
        vals[key] = v
        for value, label in options:
            row = ttk.Frame(parent, style='Surface.TFrame')
            row.pack(fill='x', pady=px(3))
            button = WordedChoice(row, value=value, variable=v, style='Card.TRadiobutton')
            button.pack(side='left', anchor='n')
            text = wraps(
                ttk.Label(row, text=label, style='Card.TLabel', justify='left', cursor='hand2'),
                parent,
                px(36),
            )
            text.pack(side='left', anchor='w', fill='x', expand=True, padx=(px(2), 0))
            text.bind(
                '<Button-1>', lambda e, b=button: b.invoke() if str(b.cget('state')) != 'disabled' else None
            )
            button.label = text
        return v

    helpers = SimpleNamespace(
        heading=heading,
        note=note,
        field=field,
        switch=switch,
        choice=choice,
        window=w,
        wrap=wrap,
        vals=vals,
        wraps=wraps,
        rewrap=rewrap,
    )
    return helpers
