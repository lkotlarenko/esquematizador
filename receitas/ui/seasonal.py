"""A slim decorative band for the special weeks: snow, sparkles, petals, little hearts, bandeirinhas.

Tk can't draw see-through layers over the controls, so the effect lives in its own thin canvas
at the top of the window. It stays cheap on purpose (the 3.7 lesson): at most ~24 small canvas
shapes, moved with ``move()`` by a single timer about 12 times a second. It rests while a search
runs, while the window is minimised, and is completely still with "Menos animação".
"""

from __future__ import annotations

import math
import random
import tkinter as tk
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from receitas.ui.app import App

FRAME_MS = 85
COUNT = 22


class SeasonBand(tk.Canvas):
    """A thin band of drifting seasonal shapes above the main window (moves canvas items, never redraws)."""

    def __init__(self, parent: tk.Misc, app: App) -> None:
        self.app = app
        self.band_height = app.px(30)
        super().__init__(parent, height=self.band_height, highlightthickness=0, borderwidth=0)
        self.season: str | None = None
        self.items: list[dict[str, Any]] = []
        self.job: str | None = None
        self.tick_count = 0
        self.rng = random.Random(7)
        self.bind('<Configure>', lambda e: self.draw(), add='+')
        self.bind('<Destroy>', lambda e: self.stop() if e.widget is self else None, add='+')

    # --- public ---------------------------------------------------------------------
    def set_season(self, season: str | None) -> None:
        """Show the band for ``season`` (a key of ``domain.seasons.SEASONS``) or hide it (None)."""
        self.season = season
        self.restyle()

    def restyle(self) -> None:
        self.configure(bg=self.app.colors['bg'])
        self.draw()

    @property
    def animating(self) -> bool:
        return self.job is not None

    # --- drawing ----------------------------------------------------------------------
    def colours(self) -> tuple[str, str, str]:
        c = self.app.colors
        return c.get('effect', c['accent']), c.get('effect_alt', c['pale']), c['accent']

    def draw(self) -> None:
        self.delete('all')
        self.items = []
        self.stop()
        if not self.season:
            return
        width = max(self.winfo_width(), self.app.px(400))
        h = self.band_height
        first, second, accent = self.colours()
        px = self.app.px
        if self.season == 'junina':
            # A string with little flags, gently swaying.
            self.create_line(0, px(4), width, px(4), fill=self.app.colors['muted'], width=1)
            colours = (accent, first, second, self.app.colors['ready_ink'])
            step = px(26)
            for i, x in enumerate(range(px(8), width, step)):
                w = px(14)
                flag = self.create_polygon(
                    x,
                    px(4),
                    x + w,
                    px(4),
                    x + w,
                    px(16),
                    x + w / 2,
                    px(12),
                    x,
                    px(16),
                    fill=colours[i % len(colours)],
                    outline='',
                )
                self.items.append({'id': flag, 'kind': 'flag', 'phase': i * 0.7, 'y': 0.0})
        else:
            for i in range(COUNT):
                fx = self.rng.uniform(0, width)
                fy = self.rng.uniform(0, h)
                size = self.rng.uniform(px(4), px(8))
                palette = (
                    (second, second, first, accent) if self.season == 'natal' else (first, first, second)
                )
                colour = palette[i % len(palette)]
                item = self.shape(fx, fy, size, colour)
                self.items.append(
                    {
                        'id': item,
                        'kind': self.season,
                        'dx': self.rng.uniform(-0.6, 0.6),
                        'dy': self.rng.uniform(0.35, 0.9),
                        'phase': self.rng.uniform(0, 6.28),
                        'colours': (colour, accent),
                    }
                )
        self.start()

    def shape(self, x: float, y: float, size: float, colour: str) -> int:
        px = self.app.px
        if self.season == 'natal':  # a snowflake: a soft dot
            return self.create_oval(x, y, x + size, y + size, fill=colour, outline='')
        if self.season == 'ano_novo':  # a four-point sparkle
            r, k = size, size / 3
            return self.create_polygon(
                x,
                y - r,
                x + k,
                y - k,
                x + r,
                y,
                x + k,
                y + k,
                x,
                y + r,
                x - k,
                y + k,
                x - r,
                y,
                x - k,
                y - k,
                fill=colour,
                outline='',
            )
        if self.season == 'pascoa':  # a petal
            return self.create_oval(x, y, x + size * 1.6, y + size, fill=colour, outline='')
        # Dia das Mães: a small heart
        return self.create_text(
            x, y, text='♥', fill=colour, font=('TkDefaultFont', max(7, int(size + px(3))))
        )

    # --- motion -----------------------------------------------------------------------
    def should_rest(self) -> bool:
        app = self.app
        if getattr(app, 'closed', False) or not self.winfo_exists():
            return True
        try:
            hidden = not self.winfo_viewable() or app.root.state() == 'iconic'
        except tk.TclError:
            hidden = True
        return hidden or getattr(app, 'busy', False)

    def start(self) -> None:
        if self.job is None and self.season and not self.app.settings.get('reduce_motion', False):
            self.job = self.after(FRAME_MS, self.tick)

    def stop(self) -> None:
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def tick(self) -> None:
        self.job = None
        if self.app.settings.get('reduce_motion', False) or not self.season:
            return
        if not self.should_rest():
            self.step()
        self.job = self.after(FRAME_MS if not self.should_rest() else 600, self.tick)

    def step(self) -> None:
        """One frame: only ``move``/``coords`` calls on a handful of shapes."""
        self.tick_count += 1
        width = max(self.winfo_width(), 1)
        h = self.band_height
        t = self.tick_count
        for item in self.items:
            if item['kind'] == 'flag':
                y = math.sin(t / 6 + item['phase']) * 1.2
                self.move(item['id'], 0, y - item['y'])
                item['y'] = y
                continue
            dx = item['dx'] + math.sin(t / 9 + item['phase']) * 0.3
            self.move(item['id'], dx, item['dy'])
            x0, y0, *_ = self.bbox(item['id']) or (0, 0)
            if y0 > h or x0 > width or x0 < -10:
                self.move(item['id'], self.rng.uniform(0, width) - x0, -y0 - self.rng.uniform(4, 10))
            if item['kind'] == 'ano_novo' and t % 6 == int(item['phase']) % 6:
                a, b = item['colours']
                current = self.itemcget(item['id'], 'fill')
                self.itemconfigure(item['id'], fill=b if current == a else a)
