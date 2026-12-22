"""Cor das letras: the colors as little squares to click, with their names, plus "Outra cor…".

Every square is a small canvas: a click (or Enter/space on it) picks its color; pointing at one
shows its name. The chosen one has a ring and a check mark. An exact color picked with "Outra
cor…" gets a square of its own at the end; a color that would be hard to read on a white page is
gently pointed out (it is still allowed: it is her document).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import colorchooser, ttk
from typing import Any

from receitas.documents.templates import COLORS, HEX_COLOR, color_name, contrast_on_white
from receitas.ui.theme.palette import mix_colour

PAGE_INK = '#1a1a1a'  # what "Automática" looks like on the page
READABLE = 4.5  # below this, a color is hard to read on white paper (WCAG AA)


def ask_color(parent: tk.Misc, current: str) -> str | None:
    """The system's color window; the chosen color as six hex digits, or None."""
    _, chosen = colorchooser.askcolor(
        color='#' + (current or '1a1a1a'), parent=parent, title='Escolha a cor das letras'
    )
    if not chosen:
        return None
    value = str(chosen).lstrip('#').upper()
    return value if HEX_COLOR.fullmatch(value) else None


class ColorSwatches:
    """The squares, the name of the chosen color and "Outra cor…"."""

    def __init__(
        self,
        parent: tk.Misc,
        app: Any,
        on_pick: Callable[[str], object],
        ask: Callable[[tk.Misc, str], str | None] = ask_color,
    ) -> None:
        self.app = app
        self.on_pick = on_pick
        self.ask = ask
        self.value = ''
        self.enabled = True
        px = app.px
        self.size = px(26)
        self.gap = px(6)
        self.frame = ttk.Frame(parent, style='Surface.TFrame')
        head = ttk.Frame(self.frame, style='Surface.TFrame')
        head.pack(fill='x')
        ttk.Label(head, text='Cor das letras', style='CardSmall.TLabel').pack(side='left')
        self.name = tk.StringVar(master=parent, value='Automática')
        ttk.Label(head, textvariable=self.name, style='CardSmall.TLabel').pack(side='right')
        self.grid = ttk.Frame(self.frame, style='Surface.TFrame')
        self.grid.pack(fill='x', pady=(px(4), 0))
        self.squares: list[tuple[tk.Canvas, str]] = []
        for value, _label in COLORS:
            self.squares.append((self._square(value), value))
        self.custom = self._square('')  # her own exact color, shown only when she has one
        self.custom_value = ''
        foot = ttk.Frame(self.frame, style='Surface.TFrame')
        foot.pack(fill='x', pady=(px(6), 0))
        self.other = ttk.Button(foot, text='Outra cor…', style='CardChip.TButton', command=self.choose_other)
        self.other.pack(side='left')
        self.warning = tk.StringVar(master=parent, value='')
        self.warning_label = ttk.Label(
            self.frame, textvariable=self.warning, style='CardSmall.TLabel', justify='left'
        )
        self.columns = 0
        self.grid.bind('<Configure>', lambda e: self.lay(e.width), add='+')
        self.lay(px(300))
        self.set('')  # drawn from the start: "Automática" is a colour to show too

    # --- the squares ----------------------------------------------------------------------
    def _square(self, value: str) -> tk.Canvas:
        c = self.app.colors
        box = tk.Canvas(
            self.grid,
            width=self.size,
            height=self.size,
            highlightthickness=0,
            borderwidth=0,
            bg=c['surface'],
            takefocus=1,
            cursor='hand2',
        )
        box.bind('<Button-1>', lambda _e: self._clicked(box), add='+')
        for key in ('<Return>', '<space>'):
            box.bind(key, lambda _e: self._clicked(box), add='+')
        box.bind('<Enter>', lambda _e: self._point(box), add='+')
        box.bind('<FocusIn>', lambda _e: self._point(box, focus=True), add='+')
        box.bind('<Leave>', lambda _e: self._show_name(), add='+')
        box.bind('<FocusOut>', lambda _e: self._unfocus(box), add='+')
        return box

    def _value_of(self, box: tk.Canvas) -> str:
        if box is self.custom:
            return self.custom_value
        return next(v for b, v in self.squares if b is box)

    def _clicked(self, box: tk.Canvas) -> None:
        if not self.enabled:
            return
        value = self._value_of(box)
        if value != self.value:
            self.set(value)
            self.on_pick(value)

    def _point(self, box: tk.Canvas, focus: bool = False) -> None:
        self.name.set(color_name(self._value_of(box)))
        if focus:
            self.draw(box, focused=True)

    def _unfocus(self, box: tk.Canvas) -> None:
        self.draw(box)
        self._show_name()

    def _show_name(self) -> None:
        self.name.set(color_name(self.value))

    def draw(self, box: tk.Canvas, focused: bool = False) -> None:
        """One square: its color, a thin border, and a ring with a check when it is the chosen one."""
        c = self.app.colors
        value = self._value_of(box)
        s, px = self.size, self.app.px
        box.delete('all')
        box.configure(bg=c['surface'])
        chosen = value == self.value and (box is self.custom) == (value not in dict(COLORS))
        inset = px(4)
        fill = '#' + value if value else '#ffffff'
        # A visible edge on any background: dark squares on the dark theme, white ones on the light.
        edge = mix_colour(c['border'], c['ink'], 0.35)
        box.create_rectangle(inset, inset, s - inset, s - inset, fill=fill, outline=edge, width=1)
        if not value:
            # Automática: a white square with a black "A", as on the page.
            box.create_text(
                s / 2, s / 2, text='A', fill=PAGE_INK, font=(self.app.font_family, max(7, s // 3), 'bold')
            )
        if chosen or focused:
            box.create_rectangle(1, 1, s - 1, s - 1, outline=c['accent'], width=2 if chosen else 1)
        if chosen and value:  # the ring is enough around the "A"
            mark = '#ffffff' if value and contrast_on_white(value) >= 3 else PAGE_INK
            k = s / 26
            points = [9 * k, 13.5 * k, 12 * k, 16.5 * k, 17.5 * k, 9.5 * k]
            box.create_line(points, fill=mark, width=max(2, px(2)))

    def lay(self, width: int) -> None:
        """As many squares per row as fit (never cut off)."""
        columns = max(4, (max(width, 1) + self.gap) // (self.size + self.gap))
        if columns == self.columns:
            return
        self.columns = columns
        boxes = [b for b, _ in self.squares] + ([self.custom] if self.custom_value else [])
        for i, box in enumerate(boxes):
            box.grid(row=i // columns, column=i % columns, padx=(0, self.gap), pady=(0, self.gap))
        if not self.custom_value:
            self.custom.grid_remove()

    # --- what the editor calls ---------------------------------------------------------------
    def set(self, value: str) -> None:
        """Show ``value`` as the chosen color (a color not in the list gets its own square)."""
        value = (value or '').upper()
        self.value = value
        if value and value not in dict(COLORS) and value != self.custom_value:
            self.custom_value = value
            self.columns = 0
            self.lay(self.grid.winfo_width() if self.grid.winfo_width() > 1 else self.app.px(300))
        for box, _ in self.squares:
            self.draw(box)
        if self.custom_value:
            self.draw(self.custom)
        self._show_name()
        readable = contrast_on_white(value) >= READABLE
        self.warning.set(
            ''
            if readable
            else 'Essa cor fica clarinha no papel branco e pode ser difícil de ler. Uma cor mais escura ajuda.'
        )
        if readable and self.warning_label.winfo_manager():
            self.warning_label.pack_forget()
        elif not readable and not self.warning_label.winfo_manager():
            self.warning_label.pack(anchor='w', fill='x', pady=(self.app.px(4), 0))

    def choose_other(self) -> None:
        """Outra cor…: the system's color window; the chosen color is used at once."""
        if not self.enabled:
            return
        chosen = self.ask(self.frame.winfo_toplevel(), self.value)
        if chosen and chosen != self.value:
            self.set(chosen)
            self.on_pick(chosen)

    def set_enabled(self, enabled: bool) -> None:
        """Modelo Padrão is read-only: the squares stay visible but don't change anything."""
        if enabled == self.enabled:
            return
        self.enabled = enabled
        cursor = 'hand2' if enabled else 'arrow'
        for box, _ in self.squares:
            box.configure(cursor=cursor, takefocus=1 if enabled else 0)
        self.custom.configure(cursor=cursor, takefocus=1 if enabled else 0)
        self.other.configure(state='normal' if enabled else 'disabled')

    def wrap(self, width: int) -> None:
        self.warning_label.configure(wraplength=max(self.app.px(120), width))

    def restyle(self) -> None:
        """Light/dark changed: redraw every square on the new background."""
        for box, _ in self.squares:
            self.draw(box)
        self.draw(self.custom)
