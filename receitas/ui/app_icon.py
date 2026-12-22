"""The program's icon: a recipe card with a softly folded corner and a heart cut out of it.

One drawing, described once on a board of 16 × 16, for everything that shows it: the windows and the
logo inside them (in the colours of the theme in use), and the files made by ``scripts/make_icon.py``
(the ``.ico``, the ``.icns``, the installer's pictures and the site). It has the colours of the main
button: the theme's accent behind, the ink that goes on it in front.

Small pictures are not the big one squeezed: up to 24 pixels the card is larger and has no flap, and
its sides always fall on whole pixels, so it stays sharp in the title bar and on the taskbar.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, NamedTuple

from PIL import Image, ImageDraw

from receitas.ui.theme.palette import mix_colour

BOARD = 16
SMALL = 24  # up to this many pixels, the simpler drawing
FOLD = 0.32  # how much of the background shows through the folded corner
ROUND = 0.55  # how far a corner's curve reaches toward the corner itself (close to a circle)

Point = tuple[float, float]


class Tones(NamedTuple):
    """The two colours of the icon (the folded corner is a mix of them)."""

    back: str
    card: str


class Outline(NamedTuple):
    """A closed shape: where it starts, then curves (two handles and an end) and lines (an end)."""

    start: Point
    steps: tuple[tuple[Point, ...], ...]


def tones(colors: Mapping[str, Any]) -> Tones:
    """The icon's colours in a palette: the same pair as the main button."""
    return Tones(colors['accent'], colors['accent_ink'])


# --- the drawing --------------------------------------------------------------------------------
def _rounded(corners: tuple[tuple[float, float, float], ...]) -> Outline:
    """Straight sides with a roundness of its own for each corner (x, y, roundness)."""
    steps: list[tuple[Point, ...]] = []
    start: Point | None = None
    for i, (x, y, r) in enumerate(corners):

        def toward(other: tuple[float, float, float], x: float = x, y: float = y, r: float = r) -> Point:
            length = math.hypot(other[0] - x, other[1] - y)
            reach = min(r, length / 2) / length
            return x + (other[0] - x) * reach, y + (other[1] - y) * reach

        begin, end = toward(corners[i - 1]), toward(corners[(i + 1) % len(corners)])
        if start is None:
            start = begin
        else:
            steps.append((begin,))
        steps.append(
            (
                (begin[0] + (x - begin[0]) * ROUND, begin[1] + (y - begin[1]) * ROUND),
                (end[0] + (x - end[0]) * ROUND, end[1] + (y - end[1]) * ROUND),
                end,
            )
        )
    assert start is not None
    return Outline(start, tuple(steps))


def _heart(x: float, y: float, width: float) -> Outline:
    k = width / 2

    def at(dx: float, dy: float) -> Point:
        return x + dx * k, y + dy * k

    return Outline(
        at(0, -0.44),
        (
            (at(0.17, -0.99), at(1.04, -1.02), at(1.04, -0.22)),
            (at(1.04, 0.32), at(0.45, 0.65), at(0, 0.96)),
            (at(-0.45, 0.65), at(-1.04, 0.32), at(-1.04, -0.22)),
            (at(-1.04, -1.02), at(-0.17, -0.99), at(0, -0.44)),
        ),
    )


def drawing(size: int) -> tuple[tuple[str, Outline], ...]:
    """What is drawn for an icon of ``size`` pixels, back to front: (``back``/``card``/``fold``, shape)."""

    def whole(value: float) -> float:  # on a whole pixel at this size
        return math.floor(value * size / BOARD + 0.5) * BOARD / size

    badge = _rounded(((0, 0, 3.6), (BOARD, 0, 3.6), (BOARD, BOARD, 3.6), (0, BOARD, 3.6)))
    small = size <= SMALL
    left, top = (whole(3), whole(2)) if small else (whole(3.5), whole(2.7))
    right, bottom, cut = BOARD - left, BOARD - top, 3.6 if small else 3.4
    edge, corner = (0.6, 1.6) if small else (0.5, 1.7)
    card = _rounded(
        (
            (left, top, corner),
            (right - cut, top, edge),
            (right, top + cut, edge),
            (right, bottom, corner),
            (left, bottom, corner),
        )
    )
    if small:
        return ('back', badge), ('card', card), ('back', _heart(8, 8.9, 6.2))
    fold = _rounded(
        ((right - cut, top + 0.02, 0.3), (right - 0.02, top + cut, 0.3), (right - cut, top + cut, 1.3))
    )
    return ('back', badge), ('card', card), ('fold', fold), ('back', _heart(8, 9.35, 4.9))


# --- pictures -----------------------------------------------------------------------------------
def _points(shape: Outline, side: int) -> list[Point]:
    """The outline on a picture ``side`` pixels wide, each side a quarter of a pixel in:
    Pillow also paints the pixel a side ends on, so exact sides would spill onto the next one."""
    half = side / 2

    def at(v: float) -> float:
        v = v * side / BOARD
        return v + max(-0.25, min(0.25, half - v))

    points, here = [shape.start], shape.start
    for step in shape.steps:
        if len(step) == 1:
            points.append(step[0])
        else:
            one, two, end = step
            for i in range(1, 17):
                t = i / 16
                a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t**3
                points.append(
                    (
                        a * here[0] + b * one[0] + c * two[0] + d * end[0],
                        a * here[1] + b * one[1] + c * two[1] + d * end[1],
                    )
                )
        here = step[-1]
    return [(at(x), at(y)) for x, y in points]


def picture(size: int, colors: Tones) -> Image.Image:
    """The icon at exactly ``size`` pixels (drawn larger and averaged down: smooth edges)."""
    side = size * (8 if size <= 128 else 4)
    paint = {'back': colors.back, 'card': colors.card, 'fold': mix_colour(colors.card, colors.back, FOLD)}
    shapes = drawing(size)
    big = Image.new('RGB', (side, side), colors.back)
    draw = ImageDraw.Draw(big)
    for tone, shape in shapes[1:]:
        draw.polygon(_points(shape, side), fill=paint[tone])
    badge = Image.new('L', (side, side), 0)
    ImageDraw.Draw(badge).polygon(_points(shapes[0][1], side), fill=255)
    out = big.resize((size, size), Image.Resampling.BOX)
    out.putalpha(badge.resize((size, size), Image.Resampling.BOX))
    return out


def for_dock(size: int, colors: Tones) -> Image.Image:
    """The icon with the margin every icon has in the Mac's Dock."""
    inner = max(1, round(size * 824 / 1024))
    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out.paste(picture(inner, colors), ((size - inner) // 2, (size - inner) // 2))
    return out


# --- SVG ----------------------------------------------------------------------------------------
def svg_shapes(size: int = 256) -> str:
    """The shapes as SVG, each with the class ``mark-back``, ``mark-card`` or ``mark-fold``."""

    def text(points: tuple[Point, ...]) -> str:
        return ' '.join(f'{x:.2f} {y:.2f}' for x, y in points)

    return ''.join(
        f'<path class="mark-{tone}" d="M{text((shape.start,))}'
        + ''.join(('L' if len(step) == 1 else 'C') + text(step) for step in shape.steps)
        + 'Z"/>'
        for tone, shape in drawing(size)
    )
