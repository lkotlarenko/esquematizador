"""Fit text into the room it has: a line ending in "…", or a label that wraps to its container."""

import tkinter as tk
from collections.abc import Callable
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any


def fit_text(text: object, font: tkfont.Font, width: int) -> str:
    """``text`` shortened with "…" so it measures at most ``width`` pixels in ``font``."""
    text = str(text)
    if width <= 0 or font.measure(text) <= width:
        return text
    while text and font.measure(text + '…') > width:
        text = text[:-1]
    return text.rstrip() + '…'


def fit_buttons(buttons: dict[Any, str], like: Any, width: int) -> None:
    """Give each button its words, ending in "…" when they are wider than ``width``.

    ``like`` is a button of the same style that always shows all its words: what it needs besides
    them (padding) is what the others need too.
    """
    font = tkfont.Font(root=like, font=ttk.Style(like).lookup(str(like.cget('style')), 'font'))
    around = max(0, like.winfo_reqwidth() - font.measure(str(like.cget('text'))))
    for button, words in buttons.items():
        fitted = fit_text(words, font, width - around)
        if str(button.cget('text')) != fitted:
            button.configure(text=fitted)


def wrap_with(label: Any, container: tk.Misc, inset: int = 0, minimum: int = 60, slack: int = 2) -> Any:
    """Keep ``label`` wrapped to ``container``'s width minus ``inset``, re-wrapping when it is resized.

    The label never asks for more width than the container has, so the container's width comes from
    the window (never from the text): no resize loop, and nothing cut off at large text sizes.
    Changes of ``slack`` pixels or fewer are ignored: where re-wrapping changes the container's own
    width a little (a grid cell sized by its text), the two can never chase each other."""

    def resized(event: tk.Event) -> None:
        if event.widget is not container:
            return
        width = max(minimum, event.width - inset)
        try:
            if abs(int(str(label.cget('wraplength') or 0)) - width) > slack:
                label.configure(wraplength=width)
        except tk.TclError:
            pass

    container.bind('<Configure>', resized, add='+')
    return label


class WordedSwitch(ttk.Checkbutton):
    """A switch whose words sit in a label beside it, so they can wrap (a ttk switch's own text can't).

    Tests and screen readers find the words in ``label``."""

    label: ttk.Label | None = None


class WordedChoice(ttk.Radiobutton):
    """An option whose words sit in a label beside it, so they can wrap."""

    label: ttk.Label | None = None


def worded_switch(
    parent: tk.Misc,
    text: str,
    variable: tk.Variable,
    *,
    switch_style: str,
    label_style: str,
    command: Callable[[], object] | None = None,
    gap: int = 8,
    minimum: int = 120,
    pady: Any = 0,
) -> WordedSwitch:
    """A switch with words that wrap into the room left beside it; clicking the words flips it too."""
    row = ttk.Frame(parent, style='Surface.TFrame')
    row.pack(fill='x', pady=pady)
    toggle = WordedSwitch(row, variable=variable, style=switch_style, command=command or '')
    toggle.pack(side='left', anchor='n')
    words = ttk.Label(row, text=text, style=label_style, justify='left', cursor='hand2')
    wrap_with(words, words, minimum=minimum).pack(side='left', fill='x', expand=True, padx=(gap, 0))

    def flip(_event: object = None) -> None:
        if str(toggle.cget('state')) != 'disabled':
            toggle.invoke()

    words.bind('<Button-1>', flip)
    toggle.label = words
    return toggle


def flow_with(container: tk.Misc, widgets: list[Any], gap: int, row_style: str = 'Surface.TFrame') -> None:
    """Lay ``widgets`` left to right in ``container`` (which must fill its width), starting a new
    line when the next one would not fit whole: nothing is cut at large text sizes."""
    rows: list[ttk.Frame] = []
    current: list[int] = []

    def arrange(width: int) -> None:
        lines: list[list[Any]] = []
        used = 0
        for widget in widgets:
            need = widget.winfo_reqwidth()
            if lines and used + need <= width:
                lines[-1].append(widget)
                used += need + gap
            else:
                lines.append([widget])
                used = need + gap
        shape = [len(line) for line in lines]
        if shape == current:
            return
        current[:] = shape
        while len(rows) < len(lines):
            rows.append(ttk.Frame(container, style=row_style))
        for index, row in enumerate(rows):
            if index < len(lines):
                row.pack(fill='x', anchor='w', pady=(0 if index == 0 else gap // 2, 0))
            else:
                row.pack_forget()
        for row, line in zip(rows, lines, strict=False):
            for widget in line:
                widget.pack(in_=row, side='left', padx=(0, gap))
                widget.lift(row)  # made before the row: drawn above it, not hidden behind

    def resized(event: tk.Event) -> None:
        if event.widget is container and event.width > 1:
            arrange(event.width)

    container.bind('<Configure>', resized, add='+')
    arrange(10**6)  # one line until the real width is known
