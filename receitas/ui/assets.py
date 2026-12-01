"""Crisp rounded shapes, icons and thumbnails drawn with Pillow.

Everything is drawn at 4× and scaled down, so edges stay smooth on any screen
and every colour follows the current theme. No external image files needed.
"""

import math

from PIL import Image, ImageDraw, ImageOps

SS = 4  # supersampling factor


def _hex(color, alpha=255):
    color = color.lstrip('#')
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def _new(w, h, color=None):
    """Transparent canvas whose invisible pixels already have the shape's colour.

    Downscaling then never bleeds black or overshoots into a light halo at the edges.
    """
    rgb = _hex(color)[:3] if color else (0, 0, 0)
    return Image.new('RGBA', (max(1, w) * SS, max(1, h) * SS), rgb + (0,))


def _done(img, w, h):
    # Box averaging (no ringing) for the exact 4x canvases; Lanczos only for odd sizes.
    if img.size == (max(1, w) * SS, max(1, h) * SS):
        return img.reduce(SS)
    return img.resize((max(1, w), max(1, h)), Image.LANCZOS)


def rounded(w, h, radius, fill, outline=None, width=1):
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


def switch(w, h, on, track_on, track_off, knob):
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


def checkbox(size, on, fill, border, accent, mark, hover=False):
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


def radio(size, on, fill, border, accent, hover=False):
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


def pill(w, h, fill):
    """A capsule on a transparent background (scrollbar thumbs)."""
    return rounded(w, h, min(w, h) // 2, fill)


# --- icons -----------------------------------------------------------------
# Each painter draws on a 24×24 grid (scaled), with a stroke in ``c``.


def _stroke(d, pts, c, s, w=2.2):
    d.line([(x * s, y * s) for x, y in pts], fill=c, width=max(1, round(w * s)), joint='curve')


def _check(d, c, s):
    _stroke(d, [(5, 12.5), (10, 17.5), (19, 7)], c, s, 2.6)


def _eye(d, c, s):
    d.ellipse((2 * s, 6.5 * s, 22 * s, 17.5 * s), outline=c, width=round(2 * s))
    d.ellipse((9 * s, 9 * s, 15 * s, 15 * s), fill=c)


def _alert(d, c, s):
    d.ellipse((2.5 * s, 2.5 * s, 21.5 * s, 21.5 * s), outline=c, width=round(2 * s))
    _stroke(d, [(12, 7), (12, 13.5)], c, s, 2.4)
    d.ellipse((10.6 * s, 15.6 * s, 13.4 * s, 18.4 * s), fill=c)


def _clock(d, c, s):
    d.ellipse((2.5 * s, 2.5 * s, 21.5 * s, 21.5 * s), outline=c, width=round(2 * s))
    _stroke(d, [(12, 6.5), (12, 12), (16, 14.5)], c, s)


def _spinner(d, c, s):
    d.arc((3 * s, 3 * s, 21 * s, 21 * s), start=200, end=470, fill=c, width=round(2.6 * s))


def _doc(d, c, s):
    d.rounded_rectangle((5 * s, 2.5 * s, 19 * s, 21.5 * s), radius=2.5 * s, outline=c, width=round(2 * s))
    for y in (8, 12, 16):
        _stroke(d, [(8.5, y), (15.5, y)], c, s, 1.8)


def _gear(d, c, s):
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


def _help(d, c, s):
    d.ellipse((2.5 * s, 2.5 * s, 21.5 * s, 21.5 * s), outline=c, width=round(2 * s))
    d.arc((8.5 * s, 6 * s, 15.5 * s, 13 * s), start=180, end=400, fill=c, width=round(2.2 * s))
    _stroke(d, [(12, 13), (12, 14.5)], c, s, 2.2)
    d.ellipse((10.7 * s, 16.4 * s, 13.3 * s, 19 * s), fill=c)


def _calendar(d, c, s):
    d.rounded_rectangle((3 * s, 4.5 * s, 21 * s, 21 * s), radius=3 * s, outline=c, width=round(2 * s))
    _stroke(d, [(3.5, 9.5), (20.5, 9.5)], c, s, 2)
    _stroke(d, [(8, 2.5), (8, 6.5)], c, s, 2.2)
    _stroke(d, [(16, 2.5), (16, 6.5)], c, s, 2.2)


def _paste(d, c, s):
    d.rounded_rectangle((4.5 * s, 4 * s, 19.5 * s, 21.5 * s), radius=2.5 * s, outline=c, width=round(2 * s))
    d.rounded_rectangle((8.5 * s, 2 * s, 15.5 * s, 6.5 * s), radius=1.5 * s, fill=c)


def _sparkle(d, c, s):
    pts = [(12, 2), (14, 10), (22, 12), (14, 14), (12, 22), (10, 14), (2, 12), (10, 10)]
    d.polygon([(x * s, y * s) for x, y in pts], fill=c)


def _pause(d, c, s):
    d.rounded_rectangle((6 * s, 4.5 * s, 10 * s, 19.5 * s), radius=1.2 * s, fill=c)
    d.rounded_rectangle((14 * s, 4.5 * s, 18 * s, 19.5 * s), radius=1.2 * s, fill=c)


def _trash(d, c, s):
    _stroke(d, [(4, 6.5), (20, 6.5)], c, s)
    _stroke(d, [(9.5, 6.5), (10, 3.5), (14, 3.5), (14.5, 6.5)], c, s, 1.8)
    d.rounded_rectangle((6 * s, 6.5 * s, 18 * s, 21 * s), radius=2 * s, outline=c, width=round(2 * s))


def _undo(d, c, s):
    d.arc((5 * s, 6 * s, 21 * s, 20 * s), start=200, end=450, fill=c, width=round(2.2 * s))
    _stroke(d, [(4, 6), (5.5, 11.5), (11, 10)], c, s)


def _refresh(d, c, s):
    d.arc((3.5 * s, 3.5 * s, 20.5 * s, 20.5 * s), start=40, end=330, fill=c, width=round(2.2 * s))
    _stroke(d, [(20.5, 3.5), (20, 9), (14.5, 8.5)], c, s)


def _play(d, c, s):
    d.rounded_rectangle((2 * s, 4.5 * s, 22 * s, 19.5 * s), radius=4 * s, outline=c, width=round(2 * s))
    d.polygon([(10 * s, 8.5 * s), (10 * s, 15.5 * s), (15.5 * s, 12 * s)], fill=c)


def _close(d, c, s):
    _stroke(d, [(6, 6), (18, 18)], c, s, 2.4)
    _stroke(d, [(18, 6), (6, 18)], c, s, 2.4)


def _more(d, c, s):
    for x in (5.5, 12, 18.5):
        d.ellipse(((x - 1.8) * s, 10.2 * s, (x + 1.8) * s, 13.8 * s), fill=c)


def _folder(d, c, s):
    d.rounded_rectangle((2.5 * s, 6 * s, 21.5 * s, 20 * s), radius=2.5 * s, outline=c, width=round(2 * s))
    _stroke(d, [(3, 7), (3.5, 4.5), (9.5, 4.5), (11.5, 7)], c, s, 2)


def _download(d, c, s):
    _stroke(d, [(12, 3), (12, 15)], c, s, 2.4)
    _stroke(d, [(7, 10.5), (12, 15.5), (17, 10.5)], c, s, 2.4)
    _stroke(d, [(4, 20), (20, 20)], c, s, 2.4)


def _heart(d, c, s):
    d.ellipse((3 * s, 4 * s, 12.5 * s, 13.5 * s), fill=c)
    d.ellipse((11.5 * s, 4 * s, 21 * s, 13.5 * s), fill=c)
    d.polygon([(3.6 * s, 10.6 * s), (20.4 * s, 10.6 * s), (12 * s, 21 * s)], fill=c)


def _chevron_down(d, c, s):
    _stroke(d, [(6, 9.5), (12, 15.5), (18, 9.5)], c, s, 2.4)


def _back(d, c, s):
    _stroke(d, [(14.5, 5.5), (8, 12), (14.5, 18.5)], c, s, 2.4)


ICONS = {
    'check': _check,
    'eye': _eye,
    'alert': _alert,
    'clock': _clock,
    'spinner': _spinner,
    'doc': _doc,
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
    'chevron_down': _chevron_down,
    'back': _back,
}


def icon(name, size, color, rotate=0):
    """A square icon of ``size`` px in ``color``."""
    img = _new(size, size, color)
    d = ImageDraw.Draw(img)
    ICONS[name](d, _hex(color), size * SS / 24)
    if rotate:
        img = img.rotate(-rotate, resample=Image.BICUBIC)
    return _done(img, size, size)


def placeholder(w, h, radius, bg, fg):
    """Neutral card picture while the real thumbnail loads (or when offline)."""
    base = rounded(w, h, radius, bg)
    glyph = icon('play', max(16, min(w, h) // 2), fg)
    base.alpha_composite(glyph, ((w - glyph.width) // 2, (h - glyph.height) // 2))
    return base


def thumbnail(source, w, h, radius):
    """Crop a video thumbnail to ``w``×``h`` with rounded corners."""
    img = ImageOps.fit(source.convert('RGBA'), (w * SS, h * SS), Image.LANCZOS)
    mask = Image.new('L', img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, img.width - 1, img.height - 1), radius=radius * SS, fill=255
    )
    img.putalpha(mask)
    return _done(img, w, h)
