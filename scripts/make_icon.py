"""Draw the program's icon and write every file that uses it.

    python scripts/make_icon.py            # write the files
    python scripts/make_icon.py --preview sheet.png

One drawing (a chef's hat that is also a recipe page, with its list checked off) is described once,
as shapes on a 1024 × 1024 board, and comes out as SVG (the site) and as pictures (the program and
the installers). Small sizes are not the big drawing squeezed: they have their own, simpler shapes,
so the taskbar and the title bar stay sharp at 16 pixels.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BOARD = 1024
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_SIZES = (16, 32, 64, 128, 256, 512, 1024)  # Pillow files 32 as 16@2x, 64 as 32@2x, and so on
TOP, BOTTOM = (178, 140, 255), (96, 56, 196)  # lavender to violet, like the 💜 of the credit line
PAPER, PAPER_SHADE = (255, 255, 255), (238, 230, 255)
INK, SOFT = (108, 68, 206), (205, 188, 246)
GOLD = (255, 209, 102)
SHADOW = (46, 20, 110)

Point = tuple[float, float]


class Circle(NamedTuple):
    """A filled circle."""

    x: float
    y: float
    r: float


class Box(NamedTuple):
    """A filled rectangle with round corners."""

    x0: float
    y0: float
    x1: float
    y1: float
    r: float


class Line(NamedTuple):
    """A stroke with round ends and corners."""

    points: tuple[Point, ...]
    width: float


class Shape(NamedTuple):
    """A closed outline."""

    points: tuple[Point, ...]


class Layer(NamedTuple):
    """Shapes of one colour, drawn as one piece."""

    color: tuple[int, int, int]
    parts: tuple[Circle | Box | Line | Shape, ...]


def squircle(margin: float = 0.0, power: float = 5.0, steps: int = 240) -> Shape:
    """The badge: a square whose sides flow into the corners (no visible start of a curve)."""
    half = BOARD / 2 - margin
    points = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        c, s = math.cos(a), math.sin(a)
        points.append(
            (
                BOARD / 2 + half * math.copysign(abs(c) ** (2 / power), c),
                BOARD / 2 + half * math.copysign(abs(s) ** (2 / power), s),
            )
        )
    return Shape(tuple(points))


def sparkle(x: float, y: float, r: float, waist: float = 0.16) -> Shape:
    """A four-pointed star with curved sides."""
    points: list[Point] = []
    for quarter in range(4):
        a, b = math.pi / 2 * quarter, math.pi / 2 * (quarter + 1)
        start, end = (math.cos(a), math.sin(a)), (math.cos(b), math.sin(b))
        middle = (math.cos((a + b) / 2) * waist, math.sin((a + b) / 2) * waist)
        for i in range(12):
            t = i / 12
            points.append(
                (
                    x + r * ((1 - t) ** 2 * start[0] + 2 * t * (1 - t) * middle[0] + t * t * end[0]),
                    y + r * ((1 - t) ** 2 * start[1] + 2 * t * (1 - t) * middle[1] + t * t * end[1]),
                )
            )
    return Shape(tuple(points))


def drawing(size: int) -> tuple[Layer, tuple[Layer, ...]]:
    """The hat (which casts the shadow) and what is drawn on it, for an icon of ``size`` pixels."""
    if size <= 24:  # the page's sides fall exactly on a pixel at 16 and at 24
        hat = (
            Circle(304, 380, 176),
            Circle(512, 324, 196),
            Circle(720, 380, 176),
            Box(256, 384, 768, 896, 72),
        )
        return Layer(PAPER, hat), (Layer(INK, (Line(((378, 640), (480, 736), (656, 540)), 124),)),)
    if size <= 40:
        hat = (
            Circle(312, 376, 152),
            Circle(500, 308, 180),
            Circle(688, 376, 152),
            Box(256, 384, 736, 864, 72),
        )
        return Layer(PAPER, hat), (
            Layer(INK, (Line(((374, 634), (466, 724), (624, 540)), 92),)),
            Layer(GOLD, (sparkle(862, 176, 128, 0.22),)),
        )
    hat = (Circle(316, 382, 148), Circle(504, 308, 182), Circle(692, 382, 148), Box(256, 390, 752, 878, 78))
    return Layer(PAPER, hat), (
        Layer(
            PAPER_SHADE,
            (
                Box(256, 498, 752, 526, 0),
                Line(((428, 392), (438, 446)), 22),
                Line(((580, 392), (570, 446)), 22),
            ),
        ),
        Layer(
            INK,
            (
                Line(((330, 628), (372, 670), (450, 580)), 48),
                Line(((330, 768), (372, 810), (450, 720)), 48),
            ),
        ),
        Layer(SOFT, (Line(((538, 628), (672, 628)), 44), Line(((538, 768), (630, 768)), 44))),
        Layer(GOLD, (sparkle(862, 188, 100), sparkle(918, 326, 44))),
    )


# --- pictures -----------------------------------------------------------------------------------
def _mask(parts: tuple[Circle | Box | Line | Shape, ...], side: int, shift: Point = (0, 0)) -> Image.Image:
    k = side / BOARD
    dx, dy = shift
    mask = Image.new('L', (side, side), 0)
    d = ImageDraw.Draw(mask)

    def dot(x: float, y: float, r: float) -> None:
        d.ellipse(((x - r + dx) * k, (y - r + dy) * k, (x + r + dx) * k, (y + r + dy) * k), fill=255)

    for part in parts:
        if isinstance(part, Circle):
            dot(*part)
        elif isinstance(part, Box):
            box = ((part.x0 + dx) * k, (part.y0 + dy) * k, (part.x1 + dx) * k, (part.y1 + dy) * k)
            d.rounded_rectangle(box, radius=part.r * k, fill=255)
        elif isinstance(part, Line):
            points = [((x + dx) * k, (y + dy) * k) for x, y in part.points]
            d.line(points, fill=255, width=round(part.width * k))
            for x, y in part.points:
                dot(x, y, part.width / 2)
        else:
            d.polygon([((x + dx) * k, (y + dy) * k) for x, y in part.points], fill=255)
    return mask


def picture(size: int, mac: bool = False) -> Image.Image:
    """The icon at ``size`` pixels. ``mac``: with the margin every icon has in the Mac's Dock."""
    inner = size if not mac else max(1, round(size * 824 / 1024))
    side = inner * max(4, math.ceil(1024 / inner))  # drawn large, then averaged down: smooth edges
    fade = Image.linear_gradient('L').resize((side, side))
    badge = Image.composite(
        Image.new('RGB', (side, side), BOTTOM), Image.new('RGB', (side, side), TOP), fade
    ).convert('RGBA')
    hat, details = drawing(inner)
    shape = _mask((squircle(),), side)
    if inner > 24:
        glow = _mask(hat.parts, side, (0, 26)).filter(ImageFilter.GaussianBlur(side * 0.028))
        badge.paste(
            Image.new('RGBA', (side, side), (*SHADOW, 255)), mask=glow.point([v * 0.36 for v in range(256)])
        )
    for layer in (hat, *details):
        badge.paste(Image.new('RGBA', (side, side), (*layer.color, 255)), mask=_mask(layer.parts, side))
    badge.putalpha(ImageChops.multiply(badge.getchannel('A'), shape))
    small = badge.resize((inner, inner), Image.Resampling.BOX)
    if not mac:
        return small
    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out.paste(small, ((size - inner) // 2, (size - inner) // 2))
    return out


# --- SVG ----------------------------------------------------------------------------------------
def _svg_part(part: Circle | Box | Line | Shape, color: str) -> str:
    def n(value: float) -> str:
        return f'{value:.1f}'.rstrip('0').rstrip('.')

    if isinstance(part, Circle):
        return f'<circle cx="{n(part.x)}" cy="{n(part.y)}" r="{n(part.r)}" fill="{color}"/>'
    if isinstance(part, Box):
        return (
            f'<rect x="{n(part.x0)}" y="{n(part.y0)}" width="{n(part.x1 - part.x0)}" '
            f'height="{n(part.y1 - part.y0)}" rx="{n(part.r)}" fill="{color}"/>'
        )
    points = ' '.join(f'{n(x)},{n(y)}' for x, y in part.points)
    if isinstance(part, Line):
        return (
            f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="{n(part.width)}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )
    return f'<polygon points="{points}" fill="{color}"/>'


def svg(size: int = 256) -> str:
    """The icon as SVG (``size`` picks the drawing: the site's tab uses the small one)."""

    def tone(rgb: tuple[int, int, int]) -> str:
        return '#{:02x}{:02x}{:02x}'.format(*rgb)

    hat, details = drawing(size)
    shadow = ''.join(_svg_part(p, tone(SHADOW)) for p in hat.parts)
    layers = ''.join(_svg_part(p, tone(layer.color)) for layer in (hat, *details) for p in layer.parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {BOARD} {BOARD}">'
        '<defs><linearGradient id="b" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{tone(TOP)}"/><stop offset="1" stop-color="{tone(BOTTOM)}"/>'
        '</linearGradient><filter id="s" x="-20%" y="-20%" width="140%" height="140%">'
        f'<feGaussianBlur stdDeviation="{BOARD * 0.028:.1f}"/></filter></defs>'
        + _svg_part(squircle(steps=120), 'url(#b)')
        + f'<g filter="url(#s)" opacity=".36" transform="translate(0 26)">{shadow}</g>'
        + layers
        + '</svg>\n'
    )


# --- files --------------------------------------------------------------------------------------
def write_all(root: Path = ROOT) -> list[Path]:
    """Write every icon file; returns their paths."""
    app, site, installer = root / 'receitas', root / 'docs', root / 'installer'
    ico = [picture(s) for s in ICO_SIZES]
    ico[-1].save(app / 'Receitas.ico', sizes=[(s, s) for s in ICO_SIZES], append_images=ico[:-1])
    icns = [picture(s, mac=True) for s in ICNS_SIZES]
    icns[-1].save(installer / 'macos' / 'Esquematizador.icns', append_images=icns[:-1])
    picture(512).save(app / 'icon.png', optimize=True)
    picture(192).save(site / 'icon.png', optimize=True)
    # Apple rounds the corners itself: a full square, with no transparent corners.
    square = Image.new('RGBA', (180, 180), (*BOTTOM, 255))
    square.paste(
        Image.composite(
            *(Image.new('RGBA', (180, 180), (*c, 255)) for c in (BOTTOM, TOP)),
            Image.linear_gradient('L').resize((180, 180)),
        )
    )
    square.alpha_composite(picture(180))
    square.convert('RGB').save(site / 'apple-touch-icon.png', optimize=True)
    (site / 'icon.svg').write_text(svg(256), encoding='utf-8')
    (site / 'favicon.svg').write_text(svg(32), encoding='utf-8')
    return [
        app / 'Receitas.ico',
        app / 'icon.png',
        installer / 'macos' / 'Esquematizador.icns',
        *(site / name for name in ('icon.png', 'apple-touch-icon.png', 'icon.svg', 'favicon.svg')),
    ]


def write_wizard(folder: Path) -> Path:
    """The pictures of the Windows installer (at 100 %, 150 % and 200 %): the icon in the corner of
    each page, and the tall one beside the first and last page. Made for each build, not kept."""
    folder.mkdir(parents=True, exist_ok=True)
    for size in (55, 83, 110, 138):
        page = Image.new('RGB', (size, size), 'white')
        mark = picture(size - 6)
        page.paste(mark, (3, 3), mark)
        page.save(folder / f'pequena-{size}.bmp')
    for width, height in ((164, 314), (246, 459), (328, 628)):
        fade = Image.linear_gradient('L').resize((width, height))
        tall = Image.composite(
            Image.new('RGB', fade.size, (223, 208, 255)), Image.new('RGB', fade.size, (248, 244, 255)), fade
        )
        mark = picture(round(width * 0.62))
        tall.paste(mark, ((width - mark.width) // 2, round(height * 0.4 - mark.height / 2)), mark)
        tall.save(folder / f'grande-{width}.bmp')
    return folder


def preview(target: Path) -> None:
    """A sheet with the icon at 16, 32, 64 and 256 pixels on light and dark, small ones also enlarged."""
    sizes = (16, 24, 32, 48, 64, 128, 256)
    sheet = Image.new('RGB', (1180, 1080), '#ffffff')
    for row, back in enumerate(('#f6f4f8', '#1b1720')):
        top = row * 540
        sheet.paste(back, (0, top, 1180, top + 540))
        x = 30
        for size in sizes:
            icon = picture(size)
            sheet.paste(icon, (x, top + 24), icon)
            x += size + 34
        x = 30
        for size, zoom in ((16, 13), (24, 9), (32, 7), (48, 5)):
            icon = picture(size)
            icon = icon.resize((size * zoom, size * zoom), Image.Resampling.NEAREST)
            sheet.paste(icon, (x, top + 292), icon)
            x += size * zoom + 34
    sheet.save(target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', type=Path)
    args = parser.parse_args()
    if args.preview:
        preview(args.preview)
        return 0
    for path in write_all():
        print(f'{path.relative_to(ROOT)}  {path.stat().st_size:,} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
