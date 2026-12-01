"""A slim decorative band for the special weeks.

Natal: falling snow under a garland of little lights. Ano Novo: confetti and twinkling sparkles.
Páscoa: drifting petals and a few pastel eggs. Dia das Mães: hearts rising. Festa Junina:
bandeirinhas swaying on a sagging string.

Tk can't draw see-through layers over the controls, so the effect lives in its own thin canvas
at the top of the window. It stays cheap on purpose (the 3.7 lesson): a few dozen small canvas
shapes changed with ``move()``, ``coords()`` and ``itemconfigure()`` by a single timer about 12
times a second; nothing is ever drawn as an image. Shapes fade in and out near the edges by
stepping their colour toward the background (Tk has no transparency), and only when the step
changes. The band rests while a search runs, while the window is minimised, and is completely
still with "Menos animação".
"""

from __future__ import annotations

import math
import random
import tkinter as tk
from typing import TYPE_CHECKING, Any

from receitas.ui.theme.palette import mix_colour

if TYPE_CHECKING:
    from receitas.ui.app import App

FRAME_MS = 85
FADE = (0.0, 0.35, 0.6, 0.85)  # each fade step moves the colour this far toward the background
BLINK_TICKS = 11  # the garland lights take turns about once a second


def star(x: float, y: float, r: float) -> list[float]:
    """A four-point sparkle of radius ``r`` centred on (x, y)."""
    k = r / 3
    return [x, y - r, x + k, y - k, x + r, y, x + k, y + k, x, y + r, x - k, y + k, x - r, y, x - k, y - k]


def turned_rect(x: float, y: float, w: float, h: float, angle: float) -> list[float]:
    """A ``w``×``h`` rectangle centred on (x, y), turned by ``angle`` radians (a piece of confetti)."""
    c, s = math.cos(angle), math.sin(angle)
    points: list[float] = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        points += [x + dx * c - dy * s, y + dx * s + dy * c]
    return points


# The classic heart curve, sampled once; drawn as a smooth polygon (no font glyph).
_HEART = [
    (
        16 * math.sin(t) ** 3 / 34,
        -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 34,
    )
    for t in (i * 2 * math.pi / 16 for i in range(16))
]


def heart(x: float, y: float, size: float) -> list[float]:
    """A heart about ``size`` wide centred on (x, y)."""
    return [v for hx, hy in _HEART for v in (x + hx * size, y + hy * size)]


def sag(x: float, span: float, top: float, depth: float) -> float:
    """Height of a string hanging in scallops of ``span`` between hooks at ``top``."""
    return top + depth * math.sin(math.pi * ((x % span) / span))


class SeasonBand(tk.Canvas):
    """A thin band of seasonal shapes above the main window (moves canvas items, never redraws)."""

    def __init__(self, parent: tk.Misc, app: App) -> None:
        self.app = app
        self.band_height = app.px(30)
        super().__init__(parent, height=self.band_height, highlightthickness=0, borderwidth=0)
        self.season: str | None = None
        self.items: list[dict[str, Any]] = []
        self.job: str | None = None
        self.tick_count = 0
        self.drawn_width = 0
        self.rng = random.Random(7)
        self.bind('<Configure>', self._resized, add='+')
        self.bind('<Destroy>', lambda e: self.stop() if e.widget is self else None, add='+')

    # --- public ---------------------------------------------------------------------
    def set_season(self, season: str | None) -> None:
        """Show the band for ``season`` (a key of ``domain.seasons.SEASONS``) or hide it (None)."""
        self.season = season
        self.restyle()

    def restyle(self) -> None:
        """Take the colours of the current theme and draw the band again."""
        self.configure(bg=self.app.colors['bg'])
        self.draw()

    @property
    def animating(self) -> bool:
        """True while the band's timer runs."""
        return self.job is not None

    # --- drawing ----------------------------------------------------------------------
    def colours(self) -> tuple[str, str, str]:
        """The season's two effect colours and its accent."""
        c = self.app.colors
        return c.get('effect', c['accent']), c.get('effect_alt', c['pale']), c['accent']

    def _resized(self, event: tk.Event) -> None:
        if abs(event.width - self.drawn_width) > 2:
            self.draw()

    def draw(self) -> None:
        """Draw the season's motif for the current width and start moving it."""
        self.delete('all')
        self.items = []
        self.stop()
        if not self.season:
            return
        self.drawn_width = max(self.winfo_width(), self.app.px(400))
        builder = {
            'natal': self._natal,
            'ano_novo': self._ano_novo,
            'pascoa': self._pascoa,
            'maes': self._maes,
            'junina': self._junina,
        }.get(self.season)
        if builder is not None:
            builder(self.drawn_width)
        for item in self.items:
            self._fade(item)
        self.start()

    def _shades(self, colour: str) -> list[str]:
        bg = self.app.colors['bg']
        return [mix_colour(colour, bg, f) for f in FADE]

    def _add(self, kind: str, item_id: int, colour: str, **extra: Any) -> dict[str, Any]:
        item = {'id': item_id, 'kind': kind, 'shades': self._shades(colour), 'level': 0, **extra}
        self.items.append(item)
        return item

    def _drifter(self, kind: str, colour: str, width: int, rising: bool = False) -> None:
        """One shape that drifts across the band (down, or up for hearts) and comes back around."""
        px, rng, h = self.app.px, self.rng, self.band_height
        x, y = rng.uniform(0, width), rng.uniform(0, h)
        size = rng.uniform(px(4), px(8))
        if kind == 'snow':
            size *= 0.8
            item_id = self.create_oval(
                x - size / 2, y - size / 2, x + size / 2, y + size / 2, fill=colour, outline=''
            )
        elif kind == 'petal':
            item_id = self.create_oval(
                x - size * 0.8, y - size / 2, x + size * 0.8, y + size / 2, fill=colour, outline=''
            )
        elif kind == 'heart':
            size *= 1.5
            item_id = self.create_polygon(*heart(x, y, size), fill=colour, outline='', smooth=True)
        elif kind == 'sparkle':
            item_id = self.create_polygon(*star(x, y, size), fill=colour, outline='')
        else:  # confetti
            size *= 0.9
            angle = rng.uniform(0, math.pi)
            item_id = self.create_polygon(
                *turned_rect(x, y, size, size * 0.45, angle), fill=colour, outline=''
            )
        speed = rng.uniform(0.35, 0.9)
        self._add(
            kind,
            item_id,
            colour,
            moving=True,
            x=x,
            y=y,
            size=size,
            dx=rng.uniform(-0.6, 0.6),
            dy=-speed if rising else speed,
            phase=rng.uniform(0, 6.28),
            angle=rng.uniform(0, math.pi),
            spin=rng.choice((-1, 1)) * rng.uniform(0.12, 0.3),
        )

    def _natal(self, width: int) -> None:
        """Snow falling under a garland of lights that take turns to glow."""
        first, second, accent = self.colours()
        px = self.app.px
        span, top, depth = px(120), px(1), px(8)
        wire = mix_colour(self.app.colors['muted'], self.app.colors['bg'], 0.45)
        points = [v for x in range(0, width + px(10), px(10)) for v in (x, sag(x, span, top, depth))]
        self.create_line(*points, fill=wire, width=1, smooth=True)
        lights = (accent, first, second)
        n = 0
        for start in range(0, width, span):
            for share in (0.3, 0.7):
                x = start + span * share
                y = sag(x, span, top, depth) + px(3)
                r = px(3)
                bulb = self.create_oval(x - r, y - r, x + r, y + r, fill=lights[n % 3], outline='')
                self._add('bulb', bulb, lights[n % 3], group=n % 2)
                n += 1
        bg = self.app.colors['bg']
        if int(bg[1:3], 16) > 128:  # light theme: a touch deeper so the snow shows
            second = mix_colour(second, self.app.colors['muted'], 0.35)
        for i in range(16):
            self._drifter('snow', (second, second, second, first)[i % 4], width)

    def _ano_novo(self, width: int) -> None:
        """Confetti turning as it falls, and sparkles that twinkle."""
        first, second, accent = self.colours()
        for i in range(12):
            self._drifter('confetti', (first, second, accent)[i % 3], width)
        for i in range(10):
            self._drifter('sparkle', (first, first, accent)[i % 3], width)

    def _pascoa(self, width: int) -> None:
        """Petals drifting down past a few small pastel eggs."""
        first, second, accent = self.colours()
        px, bg, h = self.app.px, self.app.colors['bg'], self.band_height
        for i in range(12):
            self._drifter('petal', (first, first, second)[i % 3], width)
        pastels = [mix_colour(c, bg, 0.2) for c in (first, second, accent)]
        count = 5
        for i in range(count):
            x = width * (i + 0.5) / count + self.rng.uniform(-px(30), px(30))
            w, tall = px(9), px(12)
            y = h - tall / 2 - px(2)
            colour = pastels[i % 3]
            tag = f'egg{i}'
            egg = self.create_oval(
                x - w / 2, y - tall / 2, x + w / 2, y + tall / 2, fill=colour, outline='', tags=(tag,)
            )
            stripe = mix_colour(pastels[(i + 1) % 3], bg, 0.1)
            self.create_line(
                x - w / 2 + 1, y, x + w / 2 - 1, y, fill=stripe, width=max(1, px(1.5)), tags=(tag,)
            )
            self._add('egg', egg, colour, tag=tag, phase=i * 1.3, offset=0.0, amp=0.8)

    def _maes(self, width: int) -> None:
        """Little hearts rising gently."""
        first, second, accent = self.colours()
        for i in range(14):
            self._drifter('heart', (first, first, second, accent)[i % 4], width, rising=True)

    def _junina(self, width: int) -> None:
        """Bandeirinhas on a sagging string, swaying in a gentle wave."""
        first, second, accent = self.colours()
        px = self.app.px
        span, top, depth = px(150), px(2), px(5)
        wire = self.app.colors['muted']
        points = [v for x in range(0, width + px(10), px(10)) for v in (x, sag(x, span, top, depth))]
        self.create_line(*points, fill=wire, width=1, smooth=True)
        colours = (accent, first, second, self.app.colors['ready_ink'])
        w = px(14)
        for i, x in enumerate(range(px(8), width, px(26))):
            y = sag(x + w / 2, span, top, depth)
            colour = colours[i % len(colours)]
            flag = self.create_polygon(
                x,
                y,
                x + w,
                y,
                x + w,
                y + px(12),
                x + w / 2,
                y + px(8),
                x,
                y + px(12),
                fill=colour,
                outline='',
            )
            self._add('flag', flag, colour, phase=i * 0.7, offset=0.0, amp=1.2)

    def _fade(self, item: dict[str, Any]) -> None:
        """Step a drifting shape's colour toward the background near the band's edges."""
        if not item.get('moving'):
            return
        px = self.app.px
        x, y = item['x'], item['y']
        d = min(
            y / px(9),
            (self.band_height - y) / px(9),
            x / px(28),
            (self.drawn_width - x) / px(28),
        )
        level = 0 if d >= 1 else 3 if d <= 0 else min(3, int((1 - d) * 4))
        if level != item['level']:
            item['level'] = level
            self.itemconfigure(item['id'], fill=item['shades'][level])

    # --- motion -----------------------------------------------------------------------
    def should_rest(self) -> bool:
        """True while the band should stay still: busy, minimised, hidden or closing."""
        app = self.app
        if getattr(app, 'closed', False) or not self.winfo_exists():
            return True
        try:
            hidden = not self.winfo_viewable() or app.root.state() == 'iconic'
        except tk.TclError:
            hidden = True
        return hidden or getattr(app, 'busy', False)

    def start(self) -> None:
        """Start the timer (never with "Menos animação")."""
        if self.job is None and self.season and not self.app.settings.get('reduce_motion', False):
            self.job = self.after(FRAME_MS, self.tick)

    def stop(self) -> None:
        """Stop the timer."""
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def tick(self) -> None:
        """One timer beat: a frame when awake, a slow check when resting."""
        self.job = None
        if self.app.settings.get('reduce_motion', False) or not self.season:
            return
        if not self.should_rest():
            self.step()
        self.job = self.after(FRAME_MS if not self.should_rest() else 600, self.tick)

    def step(self) -> None:
        """One frame: only ``move``/``coords``/``itemconfigure`` calls on a few dozen small shapes."""
        self.tick_count += 1
        t = self.tick_count
        width, h = self.drawn_width or max(self.winfo_width(), 1), self.band_height
        margin = self.app.px(12)
        blink = (t // BLINK_TICKS) % 2
        for item in self.items:
            kind = item['kind']
            if kind in ('flag', 'egg'):
                offset = math.sin(t / 6 + item['phase']) * item['amp']
                self.move(item.get('tag', item['id']), 0, offset - item['offset'])
                item['offset'] = offset
                continue
            if kind == 'bulb':
                level = 0 if item['group'] == blink else 2
                if level != item['level']:
                    item['level'] = level
                    self.itemconfigure(item['id'], fill=item['shades'][level])
                continue
            x = item['x'] + item['dx'] + math.sin(t / 9 + item['phase']) * 0.3
            y = item['y'] + item['dy']
            size = item['size']
            gone = y - size > h if item['dy'] > 0 else y + size < 0
            if gone or x < -margin or x > width + margin:
                x = self.rng.uniform(0, width)
                y = -size if item['dy'] > 0 else h + size
            if kind == 'sparkle':  # twinkles by size
                self.coords(
                    item['id'], *star(x, y, size * (0.55 + 0.45 * abs(math.sin(t / 5 + item['phase']))))
                )
            elif kind == 'confetti':  # turns as it falls
                item['angle'] += item['spin']
                self.coords(item['id'], *turned_rect(x, y, size, size * 0.45, item['angle']))
            else:
                self.move(item['id'], x - item['x'], y - item['y'])
            item['x'], item['y'] = x, y
            self._fade(item)
