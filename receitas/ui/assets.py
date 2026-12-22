"""Crisp rounded shapes, icons and thumbnails drawn with Pillow.

Everything is drawn at 4× and scaled down, so edges stay smooth on any screen
and every colour follows the current theme. No external image files needed.
"""

from __future__ import annotations

import math
from io import BytesIO

from PIL import IcoImagePlugin, Image, ImageDraw, ImageOps

SS = 4  # supersampling factor
CHEVRON_STROKE = 2.4  # the line of every arrow, on the icons' 24-unit board
RGBA = tuple[int, int, int, int]
Draw = ImageDraw.ImageDraw


def _hex(color: str, alpha: int = 255) -> RGBA:
    color = color.lstrip('#')
    r, g, b = (int(color[i : i + 2], 16) for i in (0, 2, 4))
    return r, g, b, alpha


def _new(w: int, h: int, color: str | None = None) -> Image.Image:
    """Transparent canvas whose invisible pixels already have the shape's colour.

    Downscaling then never bleeds black or overshoots into a light halo at the edges.
    """
    rgb = _hex(color)[:3] if color else (0, 0, 0)
    return Image.new('RGBA', (max(1, w) * SS, max(1, h) * SS), rgb + (0,))


def _done(img: Image.Image, w: int, h: int) -> Image.Image:
    # Box averaging (no ringing) for the exact 4x canvases; Lanczos only for odd sizes.
    if img.size == (max(1, w) * SS, max(1, h) * SS):
        return img.reduce(SS)
    return img.resize((max(1, w), max(1, h)), Image.Resampling.LANCZOS)


def rounded(
    w: int, h: int, radius: int, fill: str, outline: str | None = None, width: int = 1
) -> Image.Image:
    """A rounded rectangle; used as 9-slice backgrounds for cards, buttons and fields."""
    img = _new(w, h, fill or outline)
    d = ImageDraw.Draw(img)
    inset = (width * SS) // 2 if outline else 0
    box = (inset, inset, w * SS - 1 - inset, h * SS - 1 - inset)
    d.rounded_rectangle(
        box,
        radius=radius * SS,
        fill=_hex(fill) if fill else None,
        outline=_hex(outline) if outline else None,
        width=width * SS if outline else 0,
    )
    return _done(img, w, h)


def switch(w: int, h: int, on: bool, track_on: str, track_off: str, knob: str) -> Image.Image:
    """An on/off switch: a rounded track with a round knob at one end."""
    img = _new(w, h, track_on if on else track_off)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (0, 0, w * SS - 1, h * SS - 1), radius=h * SS // 2, fill=_hex(track_on if on else track_off)
    )
    pad = 3 * SS
    size = h * SS - 2 * pad
    x = w * SS - pad - size if on else pad
    d.ellipse((x, pad, x + size, pad + size), fill=_hex(knob))
    return _done(img, w, h)


def checkbox(
    size: int, on: bool, fill: str, border: str, accent: str, mark: str, hover: bool = False
) -> Image.Image:
    """A rounded check box; checked = filled accent with a white tick."""
    img = _new(size, size, accent if on else fill)
    d = ImageDraw.Draw(img)
    s = size * SS
    w = max(1, round(size * SS / 11))
    radius = round(s * 0.28)
    if on:
        d.rounded_rectangle((0, 0, s - 1, s - 1), radius=radius, fill=_hex(accent))
        k = s / 24
        d.line(
            [(6 * k, 12.5 * k), (10.2 * k, 16.8 * k), (18 * k, 7.6 * k)],
            fill=_hex(mark),
            width=max(1, round(2.8 * k)),
            joint='curve',
        )
    else:
        d.rounded_rectangle(
            (w // 2, w // 2, s - 1 - w // 2, s - 1 - w // 2),
            radius=radius,
            fill=_hex(fill),
            outline=_hex(accent if hover else border),
            width=w,
        )
    return _done(img, size, size)


def radio(size: int, on: bool, fill: str, border: str, accent: str, hover: bool = False) -> Image.Image:
    """A round option button; chosen = accent ring with a filled dot (easy to see)."""
    img = _new(size, size, accent if on else fill)
    d = ImageDraw.Draw(img)
    s = size * SS
    w = max(1, round(size * SS / (8 if on else 11)))
    ring = accent if (on or hover) else border
    d.ellipse((w // 2, w // 2, s - 1 - w // 2, s - 1 - w // 2), fill=_hex(fill), outline=_hex(ring), width=w)
    if on:
        gap = round(s * 0.27)
        d.ellipse((gap, gap, s - 1 - gap, s - 1 - gap), fill=_hex(accent))
    return _done(img, size, size)


def pill(w: int, h: int, fill: str) -> Image.Image:
    """A capsule on a transparent background (scrollbar thumbs)."""
    return rounded(w, h, min(w, h) // 2, fill)


# --- icons -----------------------------------------------------------------
# Each painter draws on a 24×24 grid (scaled), with a stroke in ``c``.


def long_pill(w: int, h: int, fill: str, background: str, middle: int) -> Image.Image:
    """A scrollbar thumb on the colour it always sits on, with a long middle.

    See-through and 16 px long, a tall thumb took Windows some fifty slow copies each time it was
    painted; opaque and with a long middle it takes four.
    """
    r = min(w, h) // 2
    drawn = flatten(pill(w, h, fill), background)
    vertical = h >= w
    ends = r + 1
    size = (w, 2 * ends + middle) if vertical else (2 * ends + middle, h)
    out = Image.new('RGB', size, fill)
    if vertical:
        strip = drawn.crop((0, h // 2, w, h // 2 + 1)).resize((w, middle), Image.Resampling.NEAREST)
        out.paste(drawn.crop((0, 0, w, ends)), (0, 0))
        out.paste(strip, (0, ends))
        out.paste(drawn.crop((0, h - ends, w, h)), (0, ends + middle))
    else:
        strip = drawn.crop((w // 2, 0, w // 2 + 1, h)).resize((middle, h), Image.Resampling.NEAREST)
        out.paste(drawn.crop((0, 0, ends, h)), (0, 0))
        out.paste(strip, (ends, 0))
        out.paste(drawn.crop((w - ends, 0, w, h)), (ends + middle, 0))
    return out


def _stroke(d: Draw, pts: list[tuple[float, float]], c: RGBA, s: float, w: float = 2.2) -> None:
    d.line([(x * s, y * s) for x, y in pts], fill=c, width=max(1, round(w * s)), joint='curve')


def _check(d: Draw, c: RGBA, s: float) -> None:
    _stroke(d, [(5, 12.5), (10, 17.5), (19, 7)], c, s, 2.6)


def _eye(d: Draw, c: RGBA, s: float) -> None:
    d.ellipse((2 * s, 6.5 * s, 22 * s, 17.5 * s), outline=c, width=round(2 * s))
    d.ellipse((9 * s, 9 * s, 15 * s, 15 * s), fill=c)


def _alert(d: Draw, c: RGBA, s: float) -> None:
    d.ellipse((2.5 * s, 2.5 * s, 21.5 * s, 21.5 * s), outline=c, width=round(2 * s))
    _stroke(d, [(12, 7), (12, 13.5)], c, s, 2.4)
    d.ellipse((10.6 * s, 15.6 * s, 13.4 * s, 18.4 * s), fill=c)


def _clock(d: Draw, c: RGBA, s: float) -> None:
    d.ellipse((2.5 * s, 2.5 * s, 21.5 * s, 21.5 * s), outline=c, width=round(2 * s))
    _stroke(d, [(12, 6.5), (12, 12), (16, 14.5)], c, s)


def _spinner(d: Draw, c: RGBA, s: float) -> None:
    d.arc((3 * s, 3 * s, 21 * s, 21 * s), start=200, end=470, fill=c, width=round(2.6 * s))


def _doc(d: Draw, c: RGBA, s: float) -> None:
    d.rounded_rectangle((5 * s, 2.5 * s, 19 * s, 21.5 * s), radius=2.5 * s, outline=c, width=round(2 * s))
    for y in (8, 12, 16):
        _stroke(d, [(8.5, y), (15.5, y)], c, s, 1.8)


def _printer(d: Draw, c: RGBA, s: float) -> None:
    w = round(2 * s)
    d.rectangle((7 * s, 3 * s, 17 * s, 8 * s), outline=c, width=w)  # paper going in
    d.rounded_rectangle((3 * s, 8 * s, 21 * s, 17 * s), radius=2.5 * s, outline=c, width=w)  # body
    d.rectangle((7 * s, 13 * s, 17 * s, 21 * s), outline=c, width=w)  # page coming out
    _stroke(d, [(9.5, 17), (14.5, 17)], c, s, 1.6)


def _gear(d: Draw, c: RGBA, s: float) -> None:
    cx = cy = 12 * s
    for i in range(8):
        a = i * math.pi / 4
        _stroke(
            d,
            [(12 + 6 * math.cos(a), 12 + 6 * math.sin(a)), (12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a))],
            c,
            s,
            3,
        )
    d.ellipse((cx - 6.6 * s, cy - 6.6 * s, cx + 6.6 * s, cy + 6.6 * s), outline=c, width=round(2.2 * s))
    d.ellipse((cx - 2.4 * s, cy - 2.4 * s, cx + 2.4 * s, cy + 2.4 * s), outline=c, width=round(2 * s))


def _help(d: Draw, c: RGBA, s: float) -> None:
    d.ellipse((2.5 * s, 2.5 * s, 21.5 * s, 21.5 * s), outline=c, width=round(2 * s))
    d.arc((8.5 * s, 6 * s, 15.5 * s, 13 * s), start=180, end=400, fill=c, width=round(2.2 * s))
    _stroke(d, [(12, 13), (12, 14.5)], c, s, 2.2)
    d.ellipse((10.7 * s, 16.4 * s, 13.3 * s, 19 * s), fill=c)


def _calendar(d: Draw, c: RGBA, s: float) -> None:
    d.rounded_rectangle((3 * s, 4.5 * s, 21 * s, 21 * s), radius=3 * s, outline=c, width=round(2 * s))
    _stroke(d, [(3.5, 9.5), (20.5, 9.5)], c, s, 2)
    _stroke(d, [(8, 2.5), (8, 6.5)], c, s, 2.2)
    _stroke(d, [(16, 2.5), (16, 6.5)], c, s, 2.2)


def _paste(d: Draw, c: RGBA, s: float) -> None:
    d.rounded_rectangle((4.5 * s, 4 * s, 19.5 * s, 21.5 * s), radius=2.5 * s, outline=c, width=round(2 * s))
    d.rounded_rectangle((8.5 * s, 2 * s, 15.5 * s, 6.5 * s), radius=1.5 * s, fill=c)


def _sparkle(d: Draw, c: RGBA, s: float) -> None:
    pts = [(12, 2), (14, 10), (22, 12), (14, 14), (12, 22), (10, 14), (2, 12), (10, 10)]
    d.polygon([(x * s, y * s) for x, y in pts], fill=c)


def _pause(d: Draw, c: RGBA, s: float) -> None:
    d.rounded_rectangle((6 * s, 4.5 * s, 10 * s, 19.5 * s), radius=1.2 * s, fill=c)
    d.rounded_rectangle((14 * s, 4.5 * s, 18 * s, 19.5 * s), radius=1.2 * s, fill=c)


def _trash(d: Draw, c: RGBA, s: float) -> None:
    _stroke(d, [(4, 6.5), (20, 6.5)], c, s)
    _stroke(d, [(9.5, 6.5), (10, 3.5), (14, 3.5), (14.5, 6.5)], c, s, 1.8)
    d.rounded_rectangle((6 * s, 6.5 * s, 18 * s, 21 * s), radius=2 * s, outline=c, width=round(2 * s))


def _undo(d: Draw, c: RGBA, s: float) -> None:
    d.arc((5 * s, 6 * s, 21 * s, 20 * s), start=200, end=450, fill=c, width=round(2.2 * s))
    _stroke(d, [(4, 6), (5.5, 11.5), (11, 10)], c, s)


def _refresh(d: Draw, c: RGBA, s: float) -> None:
    d.arc((3.5 * s, 3.5 * s, 20.5 * s, 20.5 * s), start=40, end=330, fill=c, width=round(2.2 * s))
    _stroke(d, [(20.5, 3.5), (20, 9), (14.5, 8.5)], c, s)


def _play(d: Draw, c: RGBA, s: float) -> None:
    d.rounded_rectangle((2 * s, 4.5 * s, 22 * s, 19.5 * s), radius=4 * s, outline=c, width=round(2 * s))
    d.polygon([(10 * s, 8.5 * s), (10 * s, 15.5 * s), (15.5 * s, 12 * s)], fill=c)


def _close(d: Draw, c: RGBA, s: float) -> None:
    _stroke(d, [(6, 6), (18, 18)], c, s, 2.4)
    _stroke(d, [(18, 6), (6, 18)], c, s, 2.4)


def _more(d: Draw, c: RGBA, s: float) -> None:
    for x in (5.5, 12, 18.5):
        d.ellipse(((x - 1.8) * s, 10.2 * s, (x + 1.8) * s, 13.8 * s), fill=c)


def _folder(d: Draw, c: RGBA, s: float) -> None:
    d.rounded_rectangle((2.5 * s, 6 * s, 21.5 * s, 20 * s), radius=2.5 * s, outline=c, width=round(2 * s))
    _stroke(d, [(3, 7), (3.5, 4.5), (9.5, 4.5), (11.5, 7)], c, s, 2)


def _download(d: Draw, c: RGBA, s: float) -> None:
    _stroke(d, [(12, 3), (12, 15)], c, s, 2.4)
    _stroke(d, [(7, 10.5), (12, 15.5), (17, 10.5)], c, s, 2.4)
    _stroke(d, [(4, 20), (20, 20)], c, s, 2.4)


def _heart(d: Draw, c: RGBA, s: float) -> None:
    d.ellipse((3 * s, 4 * s, 12.5 * s, 13.5 * s), fill=c)
    d.ellipse((11.5 * s, 4 * s, 21 * s, 13.5 * s), fill=c)
    d.polygon([(3.6 * s, 10.6 * s), (20.4 * s, 10.6 * s), (12 * s, 21 * s)], fill=c)


def _arrow_line(d: Draw, points: list[tuple[float, float]], c: RGBA, s: float) -> None:
    """The line of every arrow: one weight, with round ends."""
    _stroke(d, points, c, s, CHEVRON_STROKE)
    r = CHEVRON_STROKE * s / 2
    for x, y in (points[0], points[-1]):
        d.ellipse((x * s - r, y * s - r, x * s + r, y * s + r), fill=c)


def _chevron(d: Draw, c: RGBA, s: float) -> None:
    """The program's one arrow, pointing down (the other directions are this drawing, turned)."""
    _arrow_line(d, [(6, 9), (12, 15), (18, 9)], c, s)


def _external(d: Draw, c: RGBA, s: float) -> None:
    """Opens in the browser: the chevron's line, with a tail, leaving through the corner."""
    _arrow_line(d, [(7, 17), (17, 7)], c, s)
    _arrow_line(d, [(8.5, 7), (17, 7), (17, 15.5)], c, s)


def _grip(d: Draw, c: RGBA, s: float) -> None:
    """The six dots of a row that can be dragged."""
    for x in (9, 15):
        for y in (6, 12, 18):
            d.ellipse(((x - 1.6) * s, (y - 1.6) * s, (x + 1.6) * s, (y + 1.6) * s), fill=c)


ICONS = {
    'check': _check,
    'eye': _eye,
    'alert': _alert,
    'clock': _clock,
    'spinner': _spinner,
    'doc': _doc,
    'printer': _printer,
    'gear': _gear,
    'help': _help,
    'calendar': _calendar,
    'paste': _paste,
    'sparkle': _sparkle,
    'pause': _pause,
    'trash': _trash,
    'undo': _undo,
    'refresh': _refresh,
    'play': _play,
    'close': _close,
    'more': _more,
    'folder': _folder,
    'download': _download,
    'heart': _heart,
    'chevron_down': _chevron,
    'external': _external,
    'grip': _grip,
}


# The same drawing, turned (exactly the same pixels in the four directions).
TURNED = {
    'chevron_up': ('chevron_down', Image.Transpose.ROTATE_180),
    'chevron_left': ('chevron_down', Image.Transpose.ROTATE_270),
    'chevron_right': ('chevron_down', Image.Transpose.ROTATE_90),
}


def icon(name: str, size: int, color: str, rotate: int = 0) -> Image.Image:
    """A square icon of ``size`` px in ``color``."""
    if name in TURNED:
        name, turn = TURNED[name]
        return icon(name, size, color, rotate).transpose(turn)
    img = _new(size, size, color)
    d = ImageDraw.Draw(img)
    ICONS[name](d, _hex(color), size * SS / 24)
    if rotate:
        img = img.rotate(-rotate, resample=Image.Resampling.BICUBIC)
    return _done(img, size, size)


def app_mark(data: bytes, size: int) -> Image.Image:
    """The program's icon at exactly ``size`` px, from the ``.ico`` with every size in it: the drawing
    made for the nearest larger size, averaged down (never pixels skipped, which leaves jagged edges)."""
    with IcoImagePlugin.IcoImageFile(BytesIO(data)) as ico:
        sizes = sorted(ico.info['sizes'])
        ico.size = next((s for s in sizes if s[0] >= size), sizes[-1])
        img = ico.convert('RGBA')
    return img if img.width == size else img.resize((size, size), Image.Resampling.LANCZOS)


def placeholder(w: int, h: int, radius: int, bg: str, fg: str) -> Image.Image:
    """Neutral card picture while the real thumbnail loads (or when offline)."""
    base = rounded(w, h, radius, bg)
    glyph = icon('play', max(16, min(w, h) // 2), fg)
    base.alpha_composite(glyph, ((w - glyph.width) // 2, (h - glyph.height) // 2))
    return base


def widen_middle(img: Image.Image, border: int, middle: int, tall: int) -> Image.Image:
    """A 9-slice box with its flat middle widened to ``middle`` by ``tall`` pixels (corners as drawn).

    The edges and centre of a rounded box are uniform along their length, so stretching them is
    an exact copy: the result looks the same as drawing the big box, at a fraction of the cost.
    """
    w, h = img.size
    wide, high = 2 * border + middle, 2 * border + tall
    out = Image.new(img.mode, (wide, high))
    for x0, x1, nx0, nx1 in (
        (0, border, 0, border),
        (border, w - border, border, wide - border),
        (w - border, w, wide - border, wide),
    ):
        for y0, y1, ny0, ny1 in (
            (0, border, 0, border),
            (border, h - border, border, high - border),
            (h - border, h, high - border, high),
        ):
            piece = img.crop((x0, y0, x1, y1))
            if (nx1 - nx0, ny1 - ny0) != piece.size:
                piece = piece.resize((nx1 - nx0, ny1 - ny0), Image.Resampling.NEAREST)
            out.paste(piece, (nx0, ny0))
    return out


def flatten(img: Image.Image, background: str) -> Image.Image:
    """``img`` laid on a solid ``background`` (no transparency left).

    Tk on Windows paints pictures that have see-through pixels by blending them with what is
    behind, every time they are drawn; an opaque picture is a plain copy. Pictures that sit on a
    known colour (the cards) are flattened once, so scrolling repaints them cheaply.
    """
    base = Image.new('RGBA', img.size, _hex(background))
    base.alpha_composite(img.convert('RGBA'))
    return base.convert('RGB')


def thumbnail(source: Image.Image, w: int, h: int, radius: int) -> Image.Image:
    """Crop a video thumbnail to ``w``×``h`` with rounded corners."""
    img = ImageOps.fit(source.convert('RGBA'), (w * SS, h * SS), Image.Resampling.LANCZOS)
    mask = Image.new('L', img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, img.width - 1, img.height - 1), radius=radius * SS, fill=255
    )
    img.putalpha(mask)
    return _done(img, w, h)
