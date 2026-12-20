"""A slim decorative band for the special weeks.

Natal: a garland of glowing lights that take turns, pine sprigs and falling snow (with a few turning
crystals). Ano Novo: confetti, twinkling sparkles and small golden bursts. Páscoa: tumbling petals
and decorated eggs on little tufts of grass. Dia das Mães: hearts rising and gently beating, with
small twinkles. Festa Junina: two strings of bandeirinhas swaying, and two little fogueiras whose
sparks rise and fade.

Tk can't draw see-through layers over the controls, so the effect lives in its own thin canvas
at the top of the window. It stays cheap on purpose (the 3.7 lesson): a few dozen small canvas
shapes changed with ``move()``, ``coords()`` and ``itemconfigure()`` by a single timer about 12
times a second; nothing is ever drawn as an image and nothing is kept between drawings. Shapes sit
at three depths (the far ones smaller, slower and paler), and fade in and out near the edges by
stepping their colour toward the background (Tk has no transparency), only when the step changes.
The band rests while a search runs, while the window is minimised, and is completely still with
"Menos animação".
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
# Each fade step moves the colour this far toward the background (more, smaller steps: a softer fade).
FADE = (0.0, 0.18, 0.36, 0.54, 0.7, 0.86)
LAST = len(FADE) - 1
DEPTHS = (0.6, 0.8, 1.0)  # far, middle, near
BLINK_TICKS = 9  # the garland lights take turns a little faster than once a second
BURST_FRAMES = 16  # how long one golden burst lasts


def star(x: float, y: float, r: float) -> list[float]:
    """A four-point sparkle of radius ``r`` centred on (x, y)."""
    k = r / 3
    return [x, y - r, x + k, y - k, x + r, y, x + k, y + k, x, y + r, x - k, y + k, x - r, y, x - k, y - k]


def crystal(x: float, y: float, r: float, angle: float) -> list[float]:
    """A six-point snow crystal of radius ``r``, turned by ``angle``."""
    points: list[float] = []
    for i in range(12):
        a = angle + i * math.pi / 6
        d = r if i % 2 == 0 else r * 0.32
        points += [x + d * math.cos(a), y + d * math.sin(a)]
    return points


def turned_rect(x: float, y: float, w: float, h: float, angle: float) -> list[float]:
    """A ``w``×``h`` rectangle centred on (x, y), turned by ``angle`` radians (a piece of confetti)."""
    c, s = math.cos(angle), math.sin(angle)
    points: list[float] = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        points += [x + dx * c - dy * s, y + dx * s + dy * c]
    return points


def petal(x: float, y: float, w: float, h: float, angle: float) -> list[float]:
    """A pointed oval (a petal) ``w`` long and ``h`` wide, turned by ``angle``; drawn smooth."""
    c, s = math.cos(angle), math.sin(angle)
    shape = ((-w / 2, 0), (-w / 4, -h / 2), (w / 4, -h / 2), (w / 2, 0), (w / 4, h / 2), (-w / 4, h / 2))
    return [v for dx, dy in shape for v in (x + dx * c - dy * s, y + dx * s + dy * c)]


def egg(x: float, y: float, w: float, h: float) -> list[float]:
    """An egg ``w`` wide and ``h`` tall (narrower at the top), centred on (x, y); drawn smooth."""
    points: list[float] = []
    for i in range(12):
        t = i * math.pi / 6
        points += [x + w / 2 * math.cos(t) * (1 + 0.16 * math.sin(t)), y + h / 2 * math.sin(t)]
    return points


def drop(x: float, y: float, r: float) -> list[float]:
    """A little light bulb hanging from (x, y): narrow at the top, round below; drawn smooth."""
    return [x, y, x + r * 0.55, y + r * 0.7, x + r * 0.95, y + r * 1.6, x, y + r * 2.5, x - r * 0.95, y + r * 1.6,
            x - r * 0.55, y + r * 0.7]  # fmt: skip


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


def flame(x: float, base: float, w: float, h: float, lean: float) -> list[float]:
    """A small flame standing on ``base``, ``h`` tall, its tip leaning ``lean`` pixels; drawn smooth."""
    return [x - w / 2, base, x - w / 2.4, base - h * 0.45, x + lean, base - h, x + w / 2.4, base - h * 0.45,
            x + w / 2, base]  # fmt: skip


def sag(x: float, span: float, top: float, depth: float) -> float:
    """Height of a string hanging in scallops of ``span`` between hooks at ``top``."""
    return top + depth * math.sin(math.pi * ((x % span) / span))


class SeasonBand(tk.Canvas):
    """A thin band of seasonal shapes above the main window (moves canvas items, never redraws)."""

    def __init__(self, parent: tk.Misc, app: App) -> None:
        self.app = app
        self.band_height = app.px(30)  # as before: on a 768-line screen the recipes need every pixel
        super().__init__(parent, height=self.band_height, highlightthickness=0, borderwidth=0)
        self.season: str | None = None
        self.items: list[dict[str, Any]] = []
        self.job: str | None = None
        self.tick_count = 0
        self.drawn_width = 0
        self.rng = random.Random(7)
        self.fires: list[tuple[float, float]] = []  # where the Festa Junina sparks rise from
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

    @property
    def light(self) -> bool:
        """True on a light background (some shapes are drawn a touch deeper there)."""
        bg = self.app.colors['bg']
        return int(bg[1:3], 16) + int(bg[3:5], 16) + int(bg[5:7], 16) > 3 * 128

    def _resized(self, event: tk.Event) -> None:
        if abs(event.width - self.drawn_width) > 2:
            self.draw()

    def draw(self) -> None:
        """Draw the season's motif for the current width and start moving it."""
        self.delete('all')
        self.items = []
        self.stop()
        self.rng = random.Random(7)  # the same arrangement each time (no surprises on a restyle)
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

    def _shades(self, colour: str, depth: float = 1.0) -> list[str]:
        bg = self.app.colors['bg']
        base = mix_colour(colour, bg, (1 - depth) * 0.45)  # far shapes are paler
        return [mix_colour(base, bg, f) for f in FADE]

    def _add(self, kind: str, item_id: int, colour: str, depth: float = 1.0, **extra: Any) -> dict[str, Any]:
        item = {'id': item_id, 'kind': kind, 'shades': self._shades(colour, depth), 'level': 0, **extra}
        self.items.append(item)
        return item

    def _drifter(self, kind: str, colour: str, width: int, rising: bool = False) -> None:
        """One shape that drifts across the band (down, or up for hearts) and comes back around."""
        px, rng, h = self.app.px, self.rng, self.band_height
        depth = rng.choice(DEPTHS)
        x, y = rng.uniform(0, width), rng.uniform(0, h)
        size = rng.uniform(px(5), px(9)) * (0.6 + 0.4 * depth)
        angle = rng.uniform(0, math.pi)
        if kind == 'snow':
            size *= 0.75
            item_id = self.create_oval(
                x - size / 2, y - size / 2, x + size / 2, y + size / 2, fill=colour, outline=''
            )
        elif kind == 'flake':
            item_id = self.create_polygon(*crystal(x, y, size * 0.75, angle), fill=colour, outline='')
        elif kind == 'petal':
            item_id = self.create_polygon(
                *petal(x, y, size * 1.5, size * 0.8, angle), fill=colour, outline='', smooth=True
            )
        elif kind == 'heart':
            size *= 1.8
            item_id = self.create_polygon(*heart(x, y, size), fill=colour, outline='', smooth=True)
        elif kind == 'sparkle':
            item_id = self.create_polygon(*star(x, y, size), fill=colour, outline='')
        elif kind == 'spark':
            size *= 0.5
            item_id = self.create_oval(
                x - size / 2, y - size / 2, x + size / 2, y + size / 2, fill=colour, outline=''
            )
        else:  # confetti
            size *= 0.9
            item_id = self.create_polygon(
                *turned_rect(x, y, size, size * 0.45, angle), fill=colour, outline=''
            )
        speed = rng.uniform(0.35, 0.9) * (0.5 + 0.5 * depth)  # the far ones drift more slowly
        self._add(
            kind,
            item_id,
            colour,
            depth,
            moving=True,
            x=x,
            y=y,
            size=size,
            dx=rng.uniform(-0.6, 0.6) * depth,
            dy=-speed if rising else speed,
            phase=rng.uniform(0, 6.28),
            angle=angle,
            spin=rng.choice((-1, 1)) * rng.uniform(0.08, 0.26),
        )

    def _natal(self, width: int) -> None:
        """A garland of lights that take turns to glow, pine sprigs at its hooks, and falling snow."""
        first, second, accent = self.colours()
        px, c = self.app.px, self.app.colors
        span, top, depth = px(120), px(1), px(8)
        wire = mix_colour(c['muted'], c['bg'], 0.45)
        points = [v for x in range(0, width + px(10), px(10)) for v in (x, sag(x, span, top, depth))]
        self.create_line(*points, fill=wire, width=1, smooth=True)
        # Little pine sprigs (and a berry) where the garland is hooked.
        leaf = mix_colour(first, c['bg'], 0.1)
        for hook in range(0, width + span, span):
            for a in (-0.5, 0.0, 0.5):
                tip_x, tip_y = hook + math.sin(a) * px(9), top + math.cos(a) * px(7)
                self.create_polygon(
                    *petal((hook + tip_x) / 2, (top + tip_y) / 2, px(9), px(3.5), math.atan2(tip_y - top, tip_x - hook)),
                    fill=leaf, outline='', smooth=True,
                )  # fmt: skip
            r = px(2)
            self.create_oval(hook - r, top + px(2) - r, hook + r, top + px(2) + r, fill=accent, outline='')
        lights = (accent, first, second if not self.light else mix_colour(second, c['muted'], 0.3))
        n = 0
        for start in range(0, width, span):
            for share in (0.3, 0.7):
                x = start + span * share
                y = sag(x, span, top, depth)
                r = px(3.1)
                colour = lights[n % 3]
                self.create_rectangle(
                    x - r * 0.45, y - r * 0.2, x + r * 0.45, y + r * 0.6, fill=wire, outline=''
                )
                bulb = self.create_polygon(*drop(x, y + r * 0.4, r), fill=colour, outline='', smooth=True)
                # A small shine on the glass, shown while the bulb is lit.
                d = max(1.0, r * 0.32)
                shine = self.create_oval(
                    x - r * 0.45 - d, y + r * 1.5 - d, x - r * 0.45 + d, y + r * 1.5 + d,
                    fill=mix_colour(colour, c['surface'], 0.65), outline='', state='hidden',
                )  # fmt: skip
                self._add('bulb', bulb, colour, group=n % 3, halo=shine)
                n += 1
        snow = second if not self.light else mix_colour(second, c['muted'], 0.5)
        for i in range(18):
            self._drifter('snow', (snow, snow, snow, first)[i % 4], width)
        for _ in range(6):
            self._drifter('flake', snow, width)

    def _ano_novo(self, width: int) -> None:
        """Confetti turning as it falls, sparkles that twinkle and small golden bursts now and then."""
        first, second, accent = self.colours()
        px = self.app.px
        for i in range(16):
            self._drifter('confetti', (first, second, accent)[i % 3], width)
        for i in range(10):
            self._drifter('sparkle', (first, first, accent)[i % 3], width)
        for i in range(3):
            colour = first if i == 0 else accent
            rays = [
                self.create_line(
                    0, 0, 0, 0, fill=colour, width=max(1, px(1.5)), capstyle='round', state='hidden'
                )
                for _ in range(8)
            ]
            self._add('burst', rays[0], colour, rays=rays, age=0, wait=6 + i * 22, x=0.0, y=0.0)

    def _pascoa(self, width: int) -> None:
        """Petals tumbling down past decorated eggs resting on little tufts of grass."""
        first, second, accent = self.colours()
        px, c, h = self.app.px, self.app.colors, self.band_height
        bg = c['bg']
        for i in range(15):
            self._drifter('petal', (first, first, second)[i % 3], width)
        grass = mix_colour(c['ready_ink'], bg, 0.45 if self.light else 0.35)
        pastels = [mix_colour(col, bg, 0.15) for col in (first, second, accent)]
        count = 5
        for i in range(count):
            x = width * (i + 0.5) / count + self.rng.uniform(-px(30), px(30))
            w, tall = px(10), px(13)
            y = h - tall / 2 - px(3)
            colour = pastels[i % 3]
            trim = mix_colour(pastels[(i + 1) % 3], bg, 0.05)
            tag = f'egg{i}'
            shell = self.create_polygon(
                *egg(x, y, w, tall), fill=colour, outline='', smooth=True, tags=(tag,)
            )
            zig = [
                v for k in range(5) for v in (x - w / 2 + 1.5 + k * (w - 3) / 4, y + (-1.4 if k % 2 else 1.4))
            ]
            self.create_line(*zig, fill=trim, width=max(1, px(1.3)), tags=(tag,))
            for dx in (-w / 5, w / 5):
                d = px(1)
                self.create_oval(
                    x + dx - d,
                    y - tall / 4 - d,
                    x + dx + d,
                    y - tall / 4 + d,
                    fill=trim,
                    outline='',
                    tags=(tag,),
                )
            self._add('egg', shell, colour, tag=tag, phase=i * 1.3, offset=0.0, amp=0.8)
            for k, lean in enumerate((-px(3), -px(1), px(2), px(4))):
                gx = x - w / 2 - px(2) + k * (w + px(4)) / 3
                self.create_line(gx, h, gx + lean, h - px(5 + (k % 2) * 2), fill=grass, width=max(1, px(1.2)))

    def _maes(self, width: int) -> None:
        """Little hearts rising and gently beating, and a few twinkles."""
        first, second, accent = self.colours()
        px, h = self.app.px, self.band_height
        for i in range(16):
            self._drifter('heart', (first, first, second, accent)[i % 4], width, rising=True)
        for i in range(6):
            x = width * (i + 0.5) / 6 + self.rng.uniform(-px(40), px(40))
            y = self.rng.uniform(px(8), h - px(8))
            item_id = self.create_polygon(*star(x, y, 0.1), fill=second, outline='')
            self._add('glint', item_id, second, x=x, y=y, size=px(4), phase=self.rng.uniform(0, 6.28))

    def _junina(self, width: int) -> None:
        """Two strings of bandeirinhas swaying, and two little fogueiras with rising sparks."""
        first, second, accent = self.colours()
        px, c, h = self.app.px, self.app.colors, self.band_height
        colours = (accent, first, second, c['ready_ink'])
        for depth, span, top, sagging, w, step in ((1.0, px(150), px(2), px(5), px(14), px(26)),):
            wire = mix_colour(c['muted'], c['bg'], 0.55 if depth < 1 else 0.15)
            points = [v for x in range(0, width + px(10), px(10)) for v in (x, sag(x, span, top, sagging))]
            self.create_line(*points, fill=wire, width=1, smooth=True)
            tall, notch = w * 0.86, w * 0.57
            offset = 0 if depth == 1.0 else px(13)
            for i, x in enumerate(range(px(8) + offset, width, step)):
                y = sag(x + w / 2, span, top, sagging)
                colour = colours[(i + (2 if depth < 1 else 0)) % len(colours)]
                shade = mix_colour(colour, c['bg'], (1 - depth) * 0.6)
                flag = self.create_polygon(
                    x, y, x + w, y, x + w, y + tall, x + w / 2, y + notch, x, y + tall, fill=shade, outline=''
                )
                self._add('flag', flag, shade, phase=i * 0.7 + depth, offset=0.0, amp=1.2 * depth)
        # Two little fogueiras at the bottom, between the flags' tips.
        wood = mix_colour(c['muted'], c['bg'], 0.2)
        outer, inner = first, mix_colour(first, c['surface'], 0.5)
        self.fires = []
        for share in (0.27, 0.74):
            fx, base = width * share, h - px(2)
            self.create_line(
                fx - px(6), base, fx + px(6), base - px(3), fill=wood, width=max(2, px(2.2)), capstyle='round'
            )
            self.create_line(
                fx - px(6), base - px(3), fx + px(6), base, fill=wood, width=max(2, px(2.2)), capstyle='round'
            )
            big = self.create_polygon(
                *flame(fx, base - px(2), px(9), px(11), 0), fill=outer, outline='', smooth=True
            )
            self._add('flame', big, outer, x=fx, base=base - px(2), w=px(9), h=px(11), phase=share * 9)
            small = self.create_polygon(
                *flame(fx, base - px(2), px(5), px(6), 0), fill=inner, outline='', smooth=True
            )
            self._add('flame', small, inner, x=fx, base=base - px(2), w=px(5), h=px(6), phase=share * 9 + 1)
            self.fires.append((fx, base - px(8)))
        for i in range(8):
            self._drifter('spark', (first, accent)[i % 2], width, rising=True)
            spark = self.items[-1]
            spark['home'] = i % 2  # rises from this fogueira
            self._send_home(spark, self.rng.uniform(0, h))

    def _send_home(self, item: dict[str, Any], y: float | None = None) -> None:
        """Put a spark back at its fogueira (when it has risen and faded away)."""
        fx, fy = self.fires[item['home']]
        x = fx + self.rng.uniform(-self.app.px(4), self.app.px(4))
        y = fy if y is None else y
        self.move(item['id'], x - item['x'], y - item['y'])
        item['x'], item['y'] = x, y
        item['dx'] = self.rng.uniform(-0.35, 0.35)

    def _fade(self, item: dict[str, Any]) -> None:
        """Step a drifting shape's colour toward the background near the band's edges."""
        if not item.get('moving'):
            return
        px = self.app.px
        x, y = item['x'], item['y']
        d = min(
            (y + px(2)) / px(7),
            (self.band_height - y) / px(7),
            x / px(28),
            (self.drawn_width - x) / px(28),
        )
        level = 0 if d >= 1 else LAST if d <= 0 else min(LAST, int((1 - d) * (LAST + 1)))
        if item['kind'] == 'spark' and self.fires:  # bright at the fire, fading as they rise
            start = self.fires[item['home']][1]
            risen = (start - y) / max(1.0, start - self.band_height * 0.15)
            level = max(level, min(LAST, max(0, int(risen * (LAST + 1)))))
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
        lit = (t // BLINK_TICKS) % 3
        for item in self.items:
            kind = item['kind']
            if kind in ('flag', 'egg'):
                offset = math.sin(t / 6 + item['phase']) * item['amp']
                self.move(item.get('tag', item['id']), 0, offset - item['offset'])
                item['offset'] = offset
                continue
            if kind == 'bulb':
                on = item['group'] == lit
                level = 0 if on else 3
                if level != item['level']:
                    item['level'] = level
                    self.itemconfigure(item['id'], fill=item['shades'][level])
                    self.itemconfigure(item['halo'], state='normal' if on else 'hidden')
                continue
            if kind == 'glint':  # twinkles in place, now and then
                glow = max(0.0, math.sin(t / 7 + item['phase'])) ** 3
                self.coords(item['id'], *star(item['x'], item['y'], max(0.1, item['size'] * glow)))
                continue
            if kind == 'flame':
                if t % 2 == 0:  # flickers (half the frames are enough)
                    lean = math.sin(t / 2.3 + item['phase']) * item['w'] * 0.25
                    tall = item['h'] * (0.88 + 0.12 * math.sin(t / 1.7 + item['phase']))
                    self.coords(item['id'], *flame(item['x'], item['base'], item['w'], tall, lean))
                continue
            if kind == 'burst':
                self._burst(item, width, h)
                continue
            x = item['x'] + item['dx'] + math.sin(t / 9 + item['phase']) * 0.3
            y = item['y'] + item['dy']
            size = item['size']
            gone = y - size > h if item['dy'] > 0 else y + size < 0
            if kind == 'spark' and (gone or y < h * 0.15):
                self._send_home(item)
                self._fade(item)
                continue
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
            elif kind == 'flake':  # turns slowly
                item['angle'] += item['spin'] * 0.4
                self.coords(item['id'], *crystal(x, y, size * 0.75, item['angle']))
            elif kind == 'petal':  # tumbles
                item['angle'] += item['spin'] * 0.6
                self.coords(item['id'], *petal(x, y, size * 1.5, size * 0.8, item['angle']))
            elif kind == 'heart':  # beats gently while it rises
                beat = 1 + 0.07 * math.sin(t / 3 + item['phase'])
                self.coords(item['id'], *heart(x, y, size * beat))
            else:
                self.move(item['id'], x - item['x'], y - item['y'])
            item['x'], item['y'] = x, y
            self._fade(item)

    def _burst(self, item: dict[str, Any], width: int, h: int) -> None:
        """A small golden burst: eight rays open out and fade, then it waits somewhere else."""
        rays = item['rays']
        if item['wait'] > 0:
            item['wait'] -= 1
            if item['wait'] == 0:
                px = self.app.px
                item['x'] = self.rng.uniform(px(40), width - px(40))
                item['y'] = self.rng.uniform(h * 0.35, h * 0.65)
                item['age'] = 0
                item['level'] = -1
                for ray in rays:
                    self.itemconfigure(ray, state='normal')
            return
        item['age'] += 1
        age = item['age']
        if age > BURST_FRAMES:
            for ray in rays:
                self.itemconfigure(ray, state='hidden')
            item['wait'] = self.rng.randint(30, 70)
            return
        grow = 1 - (1 - age / BURST_FRAMES) ** 2  # opens fast, then slows
        reach = self.app.px(11) * grow
        for i, ray in enumerate(rays):
            a = i * math.pi / 4 + 0.2
            c, s = math.cos(a), math.sin(a)
            self.coords(
                ray,
                item['x'] + c * reach * 0.45, item['y'] + s * reach * 0.45,
                item['x'] + c * reach, item['y'] + s * reach,
            )  # fmt: skip
        level = min(LAST, max(0, (age - BURST_FRAMES // 3) * (LAST + 1) // BURST_FRAMES * 2))
        if level != item['level']:
            item['level'] = level
            for ray in rays:
                self.itemconfigure(ray, fill=item['shades'][level])
