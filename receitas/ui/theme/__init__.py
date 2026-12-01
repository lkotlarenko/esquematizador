"""Calm, rounded look for every screen: palette, fonts, ttk styles and drawn shapes.

The theme follows the computer's light/dark mode by default ("Automático").
Rounded cards, buttons, fields, badges and switches are Pillow-drawn images used
as 9-slice ttk elements, so the classic Tk widgets keep working underneath.

* ``palette``  – colours (light, dark, high contrast, seasonal accents) and the font choice
* ``elements`` – the Pillow-drawn ttk elements
* ``styles``   – ``style()``: every ttk style, in named steps
* ``widgets``  – icon, ``px()``, cached icons, cards, text boxes, text size
* ``helpers``  – keyboard shortcuts and safe modal grabs
"""

from tkinter import font as tkfont

from receitas.ui.theme.elements import ElementsMixin
from receitas.ui.theme.helpers import SHORTCUT_MODIFIERS, bind_shortcut, safe_grab
from receitas.ui.theme.palette import (
    ACCENT,
    BADGE_ICONS,
    BG,
    FONT_CANDIDATES,
    INK,
    MUTED,
    PALE,
    SEASON_PALETTES,
    palette_for,
    pick_font_family,
    seasonal_palette,
)
from receitas.ui.theme.styles import StylesMixin
from receitas.ui.theme.widgets import WidgetsMixin


class ThemeMixin(StylesMixin, ElementsMixin, WidgetsMixin):
    """Everything about how the app looks; mixed into ``App``."""

    # Named fonts made by ``style()`` (they follow the text size); declared for type checkers.
    bodyfont: tkfont.Font
    smallfont: tkfont.Font
    smallboldfont: tkfont.Font
    headingfont: tkfont.Font
    titlefont: tkfont.Font
    bigfont: tkfont.Font


__all__ = [
    'ACCENT',
    'BADGE_ICONS',
    'BG',
    'FONT_CANDIDATES',
    'INK',
    'MUTED',
    'PALE',
    'SEASON_PALETTES',
    'SHORTCUT_MODIFIERS',
    'ThemeMixin',
    'bind_shortcut',
    'palette_for',
    'pick_font_family',
    'safe_grab',
    'seasonal_palette',
]
