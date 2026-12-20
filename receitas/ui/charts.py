"""Small, calm charts drawn on a Tk canvas: ranked bars and a two-part bar.

Marks are thin with a rounded end, text always uses the theme's ink (never the bar colour), and the
bars grow in once with the app's shared motion (instant with "Menos animação").
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from receitas.ui.textfit import fit_text
from receitas.ui.theme.palette import mix_colour

if TYPE_CHECKING:
    from receitas.ui.app import App


def bar_points(x0: int, y0: float, x1: float, y1: float, radius: int) -> list[Any]:
    """A bar with a square base and a rounded data end (smooth polygon; doubled points stay sharp)."""
    r = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    return [x0, y0, x0, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0, y1, x0, y1]


def rounded_points(x0: float, y0: float, x1: float, y1: float, radius: float) -> list[float]:
    """A rectangle with all four corners rounded (smooth polygon; doubled points stay sharp)."""
    r = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    return [
        x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
        x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
    ]  # fmt: skip


class RankedBars:
    """Horizontal bars, largest first, each labelled with its name and count.

    Hovering a bar highlights its row and calls ``on_hover(label, count)`` (``None`` when leaving);
    clicking calls ``on_click(label)``.
    """

    hint: tk.StringVar | None = None  # the line under the chart, when the window shows one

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
        """Show ``(label, count)`` rows, largest first; the bars grow in unless told not to."""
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
        """Where things go for the current width: ``(width, label width, bar start, bar room)``."""
        px, c = self.app.px, self.canvas
        width = max(c.winfo_width(), px(200))
        label_w = min(px(200), int(width * 0.46))
        count_w = px(44)
        x0 = label_w + px(10)
        return width, label_w, x0, max(px(20), width - x0 - count_w)

    def draw(self) -> None:
        """Redraw the bars (only when the data, size or theme changes, never per frame)."""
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
        """Redraw the two-part bar and its legend."""
        c, colors, px = self.canvas, self.app.colors, self.app.px
        c.delete('all')
        c.configure(bg=colors['surface'])
        total = sum(n for n, _ in self.parts)
        if not total:
            return
        width = max(c.winfo_width(), px(120))
        bar, gap = px(10), px(2)
        x: float = 0
        fills = (colors['chart_a'], colors['chart_b'])
        shown = [(n, text, fill) for (n, text), fill in zip(self.parts, fills, strict=False) if n]
        for i, (n, _, fill) in enumerate(shown):
            end = width if i == len(shown) - 1 else x + max(px(4), (width - gap) * n / total)
            c.create_rectangle(x, 0, end, bar, fill=fill, width=0)
            x = end + gap
        y: float = bar + px(16)
        half = self.app.smallfont.metrics('linespace') / 2
        bottom: float = y
        for _, text, fill in shown:
            c.create_rectangle(0, y - px(5), px(10), y + px(5), fill=fill, width=0)
            # Long legends wrap inside the card (large text, narrow window) instead of being cut.
            item = c.create_text(
                px(16), y - half, text=text, anchor='nw', width=max(px(60), width - px(16)),
                fill=colors['ink'], font=self.app.smallfont,
            )  # fmt: skip
            bottom = (c.bbox(item) or (0, 0, 0, y + half))[3]
            y = bottom + px(6) + half
        if int(c.cget('height')) != int(bottom + px(4)):
            c.configure(height=bottom + px(4))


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
        # A soft light sweeping the empty bar until the first recipe is done (see ``shimmer``).
        self.glow = self.create_polygon(0, 0, 0, 0, smooth=True, width=0, state='hidden')
        self.glow_x = 0.0
        self.fill = self.create_polygon(0, 0, 0, 0, smooth=True, width=0)
        self.bind('<Configure>', lambda e: self._draw(), add='+')
        self.restyle()

    @staticmethod
    def _pill(x0: float, x1: float, h: int) -> list[Any]:
        r = h / 2
        if x1 - x0 < h:
            x1 = x0 + h
        return [x0 + r, 0, x1 - r, 0, x1, 0, x1, r, x1, h, x1 - r, h, x0 + r, h, x0, h, x0, r, x0, 0]

    def restyle(self) -> None:
        """Take the colours of the current theme."""
        c = self.app.colors
        super().configure(bg=c[self.background])
        self.itemconfigure(self.trough, fill=c['pale'])
        self.itemconfigure(self.glow, fill=mix_colour(c['pale'], c['accent'], 0.3))
        self.itemconfigure(self.fill, fill=c['accent'])

    def _draw(self) -> None:
        width = max(self.winfo_width(), self.thickness * 2)
        h = self.thickness
        self.coords(self.trough, *self._pill(0, width, h))
        share = 0.0 if self._maximum <= 0 else max(0.0, min(1.0, self._value / self._maximum))
        if share <= 0:
            self.itemconfigure(self.fill, state='hidden')
        else:
            self.stop_shimmer()
            self.itemconfigure(self.fill, state='normal')
            self.coords(self.fill, *self._pill(0, max(h, width * share), h))

    def shimmer(self) -> None:
        """One step of the soft light sweeping the bar while nothing has finished yet (one ``coords``)."""
        if self._value > 0:
            self.stop_shimmer()
            return
        width = max(self.winfo_width(), self.thickness * 2)
        h = self.thickness
        span = max(h * 3, width * 0.2)
        self.glow_x = (self.glow_x + max(2.0, width * 0.03)) % (width + span)
        x0, x1 = max(0.0, self.glow_x - span), min(float(width), self.glow_x)
        if x1 - x0 < h:
            self.itemconfigure(self.glow, state='hidden')
            return
        self.coords(self.glow, *self._pill(x0, x1, h))
        self.itemconfigure(self.glow, state='normal')

    def stop_shimmer(self) -> None:
        """Hide the shimmer (a recipe is done, or nothing is running)."""
        self.glow_x = 0.0
        self.itemconfigure(self.glow, state='hidden')

    # Takes ``value``/``maximum`` like ttk.Progressbar, so it is a drop-in replacement.
    def configure(self, cnf: dict[str, Any] | None = None, **kw: Any) -> None:  # type: ignore[override]
        """Change ``value``/``maximum`` (and any canvas option) and redraw once."""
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
        """Read ``value``/``maximum`` (or a canvas option), like ttk.Progressbar."""
        return self[key]


class Spinner(tk.Canvas):
    """A turning arc for "working…": canvas shapes only, one ``itemconfigure`` per frame.

    It replaced twelve rotated pictures swapped on a label (the same lesson as the progress bar:
    no images change while something moves).
    """

    def __init__(self, parent: tk.Misc, app: App, size: int = 26, background: str = 'surface') -> None:
        self.app = app
        self.background = background
        side = app.px(size)
        super().__init__(parent, width=side, height=side, highlightthickness=0, borderwidth=0)
        line = max(3, app.px(3.5))
        pad = line / 2 + 1
        box = (pad, pad, side - pad, side - pad)
        self.track = self.create_oval(*box, width=line)
        self.arc = self.create_arc(*box, start=90, extent=-110, style='arc', width=line)
        self.phase = 0
        self.restyle()

    def restyle(self) -> None:
        """Take the colours of the current theme."""
        c = self.app.colors
        super().configure(bg=c[self.background])
        self.itemconfigure(self.track, outline=c['pale'])
        self.itemconfigure(self.arc, outline=c['accent'])

    def turn(self, still: bool = False) -> None:
        """Next frame: the arc goes round and gently grows and shrinks (still: a calm fixed arc)."""
        if still:
            self.itemconfigure(self.arc, start=90, extent=-110)
            return
        self.phase += 1
        extent = 80 + 70 * (1 + math.sin(self.phase / 5))
        self.itemconfigure(self.arc, start=(90 - self.phase * 28) % 360, extent=-extent)
