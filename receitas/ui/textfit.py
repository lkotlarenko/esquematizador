"""Fit text into the room it has: a line ending in "…", or a label that wraps to its container."""

import tkinter as tk
from tkinter import font as tkfont
from typing import Any


def fit_text(text: object, font: tkfont.Font, width: int) -> str:
    """``text`` shortened with "…" so it measures at most ``width`` pixels in ``font``."""
    text = str(text)
    if width <= 0 or font.measure(text) <= width:
        return text
    while text and font.measure(text + '…') > width:
        text = text[:-1]
    return text.rstrip() + '…'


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
