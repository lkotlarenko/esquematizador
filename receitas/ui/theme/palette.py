"""Colours and fonts: the light/dark palettes, the seasonal accents and the font choice."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from typing import Any

# Light palette defaults, also used before the first style() call.
BG = '#faf6f3'
INK = '#392b38'
MUTED = '#6c5a67'
ACCENT = '#9b4770'
PALE = '#f2e4eb'

# Preferred interface fonts per platform; the first installed one wins.
FONT_CANDIDATES = {
    'win32': ('Segoe UI', 'Tahoma', 'Arial'),
    'darwin': ('SF Pro Text', 'Helvetica Neue', 'Helvetica', 'Arial'),
    'linux': ('Inter', 'Cantarell', 'Noto Sans', 'Ubuntu', 'DejaVu Sans', 'Liberation Sans'),
}


def pick_font_family(root: tk.Misc | None, platform: str | None = None) -> str:
    """Return a font family that exists on this computer (never a missing Windows-only font)."""
    platform = platform or sys.platform
    key = 'win32' if platform.startswith('win') else 'darwin' if platform == 'darwin' else 'linux'
    try:
        installed = {f.lower(): f for f in tkfont.families(root)}
    except tk.TclError:
        installed = {}
    for name in FONT_CANDIDATES[key]:
        if name.lower() in installed:
            return installed[name.lower()]
    return tkfont.nametofont('TkDefaultFont', root=root).actual('family')


def palette_for(dark: bool, contrast: bool = False) -> dict[str, Any]:
    """All colours used by the interface, as one dictionary."""
    if dark:
        c = dict(
            bg='#1f1a22',
            surface='#2a232d',
            surface_alt='#332a36',
            ink='#f7ecf3',
            muted='#cdb9c7',
            accent='#f2a7cf',
            chart_a='#c9739f',  # chart colours: checked for colour-blind separation
            chart_b='#b5852a',
            accent_ink='#2a1622',
            accent_hover='#f7bddb',
            accent_pressed='#e48fbd',
            pale='#3b2f3e',
            hover='#41344a',
            pressed='#4b3c52',
            border='#4a3d4c',
            field='#251f28',
            disabled_bg='#2e2831',
            disabled_ink='#857684',
            select='#5a4258',
            highlight='#2f4a3a',
            ready_bg='#20392f',
            ready_ink='#9fe0bd',
            look_bg='#47361f',
            look_ink='#ffd59a',
            attention_bg='#4c2433',
            attention_ink='#ffb3c4',
            danger='#ff9f9f',  # buttons that remove something ("Limpar", "Apagar")
            danger_ink='#2b1219',
            danger_hover='#ffb8b8',
            danger_pressed='#f28787',
            queued_bg='#353038',
            queued_ink='#d7c9d3',
            toast_bg='#f7ecf3',
            toast_ink='#2a1f2b',
            toast_action='#8a3d63',
            switch_off='#5b4d5e',
        )
        if contrast:
            c.update(
                bg='#120e14', surface='#1d171f', ink='#ffffff', muted='#eadbe5', border='#a5859b',
                disabled_ink='#b8a9b5',  # greyed-out, but still easy to read in high contrast
            )  # fmt: skip
    else:
        c = dict(
            bg=BG,
            surface='#ffffff',
            surface_alt='#f6eef2',
            ink=INK,
            muted=MUTED,
            accent=ACCENT,
            chart_a=ACCENT,
            chart_b='#b07a12',
            accent_ink='#ffffff',
            accent_hover='#8a3d63',
            accent_pressed='#783455',
            pale=PALE,
            hover='#ead3df',
            pressed='#dfbccd',
            border='#e6d9e0',
            field='#ffffff',
            disabled_bg='#efe9ec',
            disabled_ink='#a3949e',
            select='#f0d9e5',
            highlight='#e3f1d8',
            ready_bg='#e3f3e8',
            ready_ink='#1e6b43',
            look_bg='#fff1d9',
            look_ink='#8a5200',
            attention_bg='#fde3e8',
            attention_ink='#a1243f',
            danger='#a1243f',
            danger_ink='#ffffff',
            danger_hover='#8c1f37',
            danger_pressed='#781a2f',
            queued_bg='#f1ecef',
            queued_ink='#6c5a67',
            toast_bg='#2f2530',
            toast_ink='#fbf3f8',
            toast_action='#f7bddb',
            switch_off='#d6cad1',
        )
        if contrast:
            c.update(
                bg='#ffffff', ink='#140d15', muted='#3d2f39', accent='#74204c', border='#8f6f84',
                disabled_ink='#6e5f69',
            )  # fmt: skip
    return c


# Seasonal accents (readability checked: ≥ 5:1 for text, light and dark). Status colours never change.
SEASON_PALETTES = {
    'natal': (
        dict(
            accent='#b3263a',
            accent_hover='#9a1f31',
            accent_pressed='#851a2a',
            pale='#f9e3e6',
            hover='#f3d0d5',
            pressed='#eab9c0',
            select='#f6dadf',
            chart_a='#b3263a',
            toast_action='#ffb3be',
            effect='#2e7d4f',
            effect_alt='#c9d8e8',
        ),
        dict(
            accent='#ff8f9e',
            accent_ink='#2a1216',
            accent_hover='#ffa9b4',
            accent_pressed='#f27a8b',
            pale='#3d2a2e',
            hover='#47303a',
            pressed='#52363f',
            select='#5c3b42',
            chart_a='#e0707f',
            toast_action='#a3243a',
            effect='#7fd3a0',
            effect_alt='#f4f1f6',
        ),
    ),
    'ano_novo': (
        dict(
            accent='#8a6400',
            accent_hover='#745400',
            accent_pressed='#614600',
            pale='#f6edd6',
            hover='#efe0bb',
            pressed='#e6d19e',
            select='#f3e6c4',
            chart_a='#8a6400',
            toast_action='#f2cf73',
            effect='#c9a227',
            effect_alt='#b3263a',
        ),
        dict(
            accent='#f2c45a',
            accent_ink='#2a2008',
            accent_hover='#f7d47f',
            accent_pressed='#e3b13f',
            pale='#3a3324',
            hover='#453c2a',
            pressed='#504530',
            select='#5a4d33',
            chart_a='#d9a93c',
            toast_action='#8a6400',
            effect='#f2c45a',
            effect_alt='#f7a6c7',
        ),
    ),
    'pascoa': (
        dict(
            accent='#6f45a8',
            accent_hover='#5e3a91',
            accent_pressed='#4f317a',
            pale='#ece4f6',
            hover='#ded0f0',
            pressed='#cfbbe8',
            select='#e6dbf4',
            chart_a='#6f45a8',
            toast_action='#d4bfff',
            effect='#b9a0e6',
            effect_alt='#f2c45a',
        ),
        dict(
            accent='#c9aaff',
            accent_ink='#1e1430',
            accent_hover='#d8c0ff',
            accent_pressed='#b793f5',
            pale='#322b40',
            hover='#3b324c',
            pressed='#453a58',
            select='#4c4063',
            chart_a='#a98ae0',
            toast_action='#6f45a8',
            effect='#c9aaff',
            effect_alt='#f2d27a',
        ),
    ),
    'maes': (
        dict(
            accent='#b8366a',
            accent_hover='#9f2d5b',
            accent_pressed='#87264d',
            pale='#fbe3ec',
            hover='#f5cfdd',
            pressed='#edb8cc',
            select='#f8d9e5',
            chart_a='#b8366a',
            toast_action='#ffb3cf',
            effect='#e57fa6',
            effect_alt='#c9a2e8',
        ),
        dict(
            accent='#ff9cc2',
            accent_ink='#2b1420',
            accent_hover='#ffb6d2',
            accent_pressed='#f285b0',
            pale='#3f2a35',
            hover='#4a313e',
            pressed='#553847',
            select='#5e3d4f',
            chart_a='#e07fa6',
            toast_action='#b8366a',
            effect='#ff9cc2',
            effect_alt='#d9b8ff',
        ),
    ),
    'junina': (
        dict(
            accent='#a94a12',
            accent_hover='#913f0e',
            accent_pressed='#7a350c',
            pale='#fbe7d9',
            hover='#f5d4bd',
            pressed='#edc0a0',
            select='#f8decb',
            chart_a='#a94a12',
            toast_action='#ffb98a',
            effect='#e8a33d',
            effect_alt='#2e7dbf',
        ),
        dict(
            accent='#ffab73',
            accent_ink='#2b170a',
            accent_hover='#ffc095',
            accent_pressed='#f2955a',
            pale='#3e2e24',
            hover='#49362a',
            pressed='#543d30',
            select='#5d4435',
            chart_a='#e08a52',
            toast_action='#a94a12',
            effect='#ffcf6b',
            effect_alt='#7fb8e8',
        ),
    ),
}


def seasonal_palette(colors: dict[str, Any], season: str | None, dark: bool) -> dict[str, Any]:
    """The palette with the season's accents (None or unknown season: unchanged)."""
    if season not in SEASON_PALETTES:
        return colors
    tuned = dict(colors, **SEASON_PALETTES[season][1 if dark else 0])
    # A soft tint of the season on the quiet surfaces too: card borders, inset panels and the
    # switches' off track lean a little toward the accent, so the whole window feels in season.
    # Text, backgrounds and the status colours never change (they stay readable and familiar).
    tuned['border'] = mix_colour(colors['border'], tuned['accent'], 0.2 if dark else 0.16)
    tuned['surface_alt'] = mix_colour(colors['surface_alt'], tuned['pale'], 0.55)
    tuned['switch_off'] = mix_colour(colors['switch_off'], tuned['accent'], 0.12)
    return tuned


def mix_colour(colour: str, other: str, amount: float) -> str:
    """``colour`` moved ``amount`` (0–1) of the way toward ``other``; both are ``#rrggbb``."""
    a = [int(colour[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i : i + 2], 16) for i in (1, 3, 5)]
    amount = max(0.0, min(1.0, amount))
    return '#' + ''.join(f'{round(x + (y - x) * amount):02x}' for x, y in zip(a, b, strict=True))


BADGE_ICONS = {'ready': 'check', 'look': 'eye', 'attention': 'alert', 'queued': 'clock', 'working': 'spinner'}
