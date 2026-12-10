"""The credit line, "Criado com 💜 pela Elly", with its heart drawn instead of typed.

On Windows, Tk looks through every font installed for one that has the 💜, which froze the
window for one to two seconds the first time the line was shown. A drawn heart costs nothing.
"""

from __future__ import annotations

from tkinter import ttk
from typing import Any

from receitas.texts import CREDIT

HEART = '💜'
PURPLE = '#9b6bdf'  # readable on both the light and the dark surfaces


class CreditLine(ttk.Frame):
    """The words around a small purple heart. ``text`` is the whole line (for tests)."""

    def __init__(self, parent: Any, app: Any, style: str, frame_style: str = 'TFrame') -> None:
        super().__init__(parent, style=frame_style)
        self.text = CREDIT
        before, after = (part.strip() for part in CREDIT.split(HEART))
        self.heart = app.icon('heart', 18, PURPLE)  # kept here: Tk forgets pictures nobody holds
        gap = app.px(5)
        ttk.Label(self, text=before, style=style).pack(side='left')
        ttk.Label(self, image=self.heart, style=style).pack(side='left', padx=gap)
        ttk.Label(self, text=after, style=style).pack(side='left')
