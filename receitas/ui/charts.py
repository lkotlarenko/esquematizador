"""Small, calm charts drawn on a Tk canvas: ranked bars and a two-part bar.

Marks are thin with a rounded end, text always uses the theme's ink (never the bar colour), and the
bars grow in once with the app's shared motion (instant with "Menos animação").
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from receitas.ui.textfit import fit_text

if TYPE_CHECKING:
    from receitas.ui.app import App


def bar_points(x0: int, y0: float, x1: float, y1: float, radius: int) -> list[Any]:
    """A bar with a square base and a rounded data end (smooth polygon; doubled points stay sharp)."""
    r = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    return [x0, y0, x0, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0, y1, x0, y1]


class RankedBars:
    """Horizontal bars, largest first, each labelled with its name and count.

    Hovering a bar highlights its row and calls ``on_hover(label, count)`` (``None`` when leaving);
    clicking calls ``on_click(label)``.
    """

    ROW = 32
    BAR = 14

    def __init__(
        self,
        app: App,
        parent: tk.Misc,
        on_click: Callable[..., Any] | None = None,
        on_hover: Callable[..., Any] | None = None,
        unit: tuple[str, str] = ('receita', 'receitas'),
    ) -> None:
        self.app = app
        self.on_click = on_click
        self.on_hover = on_hover
        self.unit = unit
        self.items: list[tuple[str, int]] = []
        self.progress = 1.0
        self.hover: int | None = None
        self.canvas = tk.Canvas(parent, highlightthickness=0, borderwidth=0, height=app.px(self.ROW))
        self.canvas.bind('<Configure>', lambda e: self.draw())
        self.canvas.bind('<Motion>', self._motion)
        self.canvas.bind('<Leave>', lambda e: self._set_hover(None))
        self.canvas.bind('<Button-1>', self._click)

    def set(self, items: list[tuple[str, int]], animate: bool = True) -> None:
        self.items = list(items)
        self.hover = None
        self.canvas.configure(height=self.app.px(self.ROW) * max(1, len(self.items)))
        key = f'bars-{id(self)}'
        if animate:
            self.progress = 0.0
            self.app.motion.tween(0.0, 1.0, 520, self._grow, key=key)
        else:
            self.app.motion.cancel(key)
            self.progress = 1.0
        self.draw()

    def _grow(self, value: float) -> None:
        self.progress = value
        if self.canvas.winfo_exists():
            self.draw()

    def geometry(self) -> tuple[int, int, int, int]:
        px, c = self.app.px, self.canvas
        width = max(c.winfo_width(), px(200))
        label_w = min(px(200), int(width * 0.46))
        count_w = px(44)
        x0 = label_w + px(10)
        return width, label_w, x0, max(px(20), width - x0 - count_w)

    def draw(self) -> None:
        c, colors, px = self.canvas, self.app.colors, self.app.px
        c.delete('all')
        c.configure(bg=colors['surface'])
        if not self.items:
            return
        width, label_w, x0, span = self.geometry()
        top = max(n for _, n in self.items) or 1
        row, bar = px(self.ROW), px(self.BAR)
        font, bold = self.app.bodyfont, self.app.smallboldfont
        for i, (label, count) in enumerate(self.items):
            y = i * row
            mid = y + row / 2
            if i == self.hover:
                c.create_rectangle(0, y + px(2), width, y + row - px(2), fill=colors['hover'], width=0)
            c.create_text(
                0, mid, text=fit_text(label, font, label_w), anchor='w', fill=colors['ink'], font=font
            )
            length = max(px(8), span * count / top * self.progress)
            fill = colors['accent_hover'] if i == self.hover else colors['chart_a']
            c.create_polygon(
                bar_points(x0, mid - bar / 2, x0 + length, mid + bar / 2, px(4)), fill=fill, smooth=True
            )
            c.create_text(
                x0 + length + px(8), mid, text=str(count), anchor='w', fill=colors['muted'], font=bold
            )

    def _row_at(self, y: float) -> int | None:
        i = int(y // self.app.px(self.ROW))
        return i if 0 <= i < len(self.items) else None

    def _set_hover(self, i: int | None) -> None:
        if i == self.hover:
            return
        self.hover = i
        self.canvas.configure(cursor='hand2' if i is not None and self.on_click else '')
        self.draw()
        if self.on_hover:
            self.on_hover(*(self.items[i] if i is not None else (None, None)))

    def _motion(self, event: tk.Event) -> None:
        self._set_hover(self._row_at(event.y))

    def _click(self, event: tk.Event) -> None:
        i = self._row_at(event.y)
        if i is not None and self.on_click:
            self.on_click(self.items[i][0])


class SplitBar:
    """One thin bar in two parts (e.g. read from the description vs. heard in the video), with a legend."""

    def __init__(self, app: App, parent: tk.Misc) -> None:
        self.app = app
        self.parts: list[tuple[int, str]] = []
        self.canvas = tk.Canvas(parent, highlightthickness=0, borderwidth=0, height=app.px(60))
        self.canvas.bind('<Configure>', lambda e: self.draw())

    def set(self, parts: list[tuple[int, str]]) -> None:
        """``parts``: [(count, legend text), (count, legend text)]."""
        self.parts = list(parts)
        self.draw()

    def draw(self) -> None:
        c, colors, px = self.canvas, self.app.colors, self.app.px
        c.delete('all')
        c.configure(bg=colors['surface'])
        total = sum(n for n, _ in self.parts)
        if not total:
            return
        width = max(c.winfo_width(), px(120))
        bar, gap = px(10), px(2)
        x = 0
        fills = (colors['chart_a'], colors['chart_b'])
        shown = [(n, text, fill) for (n, text), fill in zip(self.parts, fills, strict=False) if n]
        for i, (n, _, fill) in enumerate(shown):
            end = width if i == len(shown) - 1 else x + max(px(4), (width - gap) * n / total)
            c.create_rectangle(x, 0, end, bar, fill=fill, width=0)
            x = end + gap
        y = bar + px(16)
        for _, text, fill in shown:
            c.create_rectangle(0, y - px(5), px(10), y + px(5), fill=fill, width=0)
            c.create_text(px(16), y, text=text, anchor='w', fill=colors['ink'], font=self.app.smallfont)
            y += px(22)
        c.configure(height=y - px(8))


class ProgressBar(tk.Canvas):
    """A thin rounded progress bar drawn with two canvas shapes.

    The image-based ttk bar was redrawn from stretched pictures on every step of its smooth
    animation, which kept the window busy on Windows. Here a step only moves one rectangle.
    Same small API as ttk.Progressbar: ``bar['value']``, ``bar['maximum']``, ``configure``.
    """

    def __init__(self, parent: tk.Misc, app: App, background: str = 'surface') -> None:
        self.app = app
        self.background = background
        self.thickness = app.px(10)
        super().__init__(parent, height=self.thickness, highlightthickness=0, borderwidth=0)
        self._value, self._maximum = 0.0, 100.0
        self.trough = self.create_polygon(0, 0, 0, 0, smooth=True, width=0)
        self.fill = self.create_polygon(0, 0, 0, 0, smooth=True, width=0)
        self.bind('<Configure>', lambda e: self._draw(), add='+')
        self.restyle()

    @staticmethod
    def _pill(x0: int, x1: float, h: int) -> list[Any]:
        r = h / 2
        if x1 - x0 < h:
            x1 = x0 + h
        return [x0 + r, 0, x1 - r, 0, x1, 0, x1, r, x1, h, x1 - r, h, x0 + r, h, x0, h, x0, r, x0, 0]

    def restyle(self) -> None:
        c = self.app.colors
        super().configure(bg=c[self.background])
        self.itemconfigure(self.trough, fill=c['pale'])
        self.itemconfigure(self.fill, fill=c['accent'])

    def _draw(self) -> None:
        width = max(self.winfo_width(), self.thickness * 2)
        h = self.thickness
        self.coords(self.trough, *self._pill(0, width, h))
        share = 0.0 if self._maximum <= 0 else max(0.0, min(1.0, self._value / self._maximum))
        if share <= 0:
            self.itemconfigure(self.fill, state='hidden')
        else:
            self.itemconfigure(self.fill, state='normal')
            self.coords(self.fill, *self._pill(0, max(h, width * share), h))

    # Takes ``value``/``maximum`` like ttk.Progressbar, so it is a drop-in replacement.
    def configure(self, cnf: dict[str, Any] | None = None, **kw: Any) -> None:  # type: ignore[override]
        kw = dict(cnf or {}, **kw)
        changed = False
        for key in ('value', 'maximum'):
            if key in kw:
                setattr(self, '_' + key, float(kw.pop(key)))
                changed = True
        if kw:
            super().configure(**kw)
        if changed:
            self._draw()

    config = configure  # type: ignore[assignment]

    def __setitem__(self, key: str, value: float) -> None:
        self.configure(None, **{key: value})

    def __getitem__(self, key: str) -> Any:
        if key in ('value', 'maximum'):
            return getattr(self, '_' + key)
        return super().__getitem__(key)

    def cget(self, key: str) -> Any:
        return self[key]
