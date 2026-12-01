"""Fit a line of text into a width, ending in "…" instead of being cut mid-letter."""

from tkinter import font as tkfont


def fit_text(text: object, font: tkfont.Font, width: int) -> str:
    """``text`` shortened with "…" so it measures at most ``width`` pixels in ``font``."""
    text = str(text)
    if width <= 0 or font.measure(text) <= width:
        return text
    while text and font.measure(text + '…') > width:
        text = text[:-1]
    return text.rstrip() + '…'
