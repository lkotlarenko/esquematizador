"""Every palette stays readable: Claro, Escuro, Alto contraste and every special week, light and dark.

WCAG 2 contrast ratios, computed: body text and its quieter grey need 4.5:1 (7:1 in Alto contraste),
and so do the accent text, the words on buttons (filled, hovered and pressed), the status pills and
the toasts. A palette tweak that makes anything hard to read fails here, not on her screen.
"""

import unittest

from receitas.ui.theme.palette import SEASON_PALETTES, palette_for, seasonal_palette


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


SURFACES = ('bg', 'surface', 'surface_alt', 'field', 'pale')
PAIRS = [
    *(('ink', s) for s in (*SURFACES, 'hover', 'pressed', 'select', 'highlight')),
    *(('muted', s) for s in SURFACES),
    *(('accent', s) for s in ('bg', 'surface', 'surface_alt', 'pale')),
    *(('accent_ink', s) for s in ('accent', 'accent_hover', 'accent_pressed')),
    *(('danger_ink', s) for s in ('danger', 'danger_hover', 'danger_pressed')),
    ('danger', 'surface'),
    ('ready_ink', 'ready_bg'),
    ('look_ink', 'look_bg'),
    ('attention_ink', 'attention_bg'),
    ('queued_ink', 'queued_bg'),
    ('ready_ink', 'surface'),
    ('look_ink', 'surface'),
    ('attention_ink', 'surface'),
    ('toast_ink', 'toast_bg'),
    ('toast_action', 'toast_bg'),
]


def palettes():
    for dark in (False, True):
        mode = 'escuro' if dark else 'claro'
        yield mode, palette_for(dark), False
        yield f'{mode} + alto contraste', palette_for(dark, True), True
        for key in SEASON_PALETTES:
            yield f'{mode} · {key}', seasonal_palette(palette_for(dark), key, dark), False


class Contrast(unittest.TestCase):
    def test_every_palette_is_readable(self):
        for name, colours, high_contrast in palettes():
            for fg, bg in PAIRS:
                need = 7.0 if high_contrast and fg in ('ink', 'muted') else 4.5
                with self.subTest(palette=name, pair=f'{fg} on {bg}'):
                    self.assertGreaterEqual(ratio(colours[fg], colours[bg]), need)

    def test_special_weeks_tint_only_the_quiet_surfaces(self):
        # Text, backgrounds and the status colours never change in a special week.
        for dark in (False, True):
            base = palette_for(dark)
            for key in SEASON_PALETTES:
                tuned = seasonal_palette(base, key, dark)
                for same in (
                    'ink',
                    'muted',
                    'bg',
                    'surface',
                    'field',
                    'ready_ink',
                    'attention_ink',
                    'danger',
                ):
                    self.assertEqual(tuned[same], base[same], (key, dark, same))

    def test_the_danger_button_is_clearly_different_from_the_main_one(self):
        for dark in (False, True):
            for contrast in (False, True):
                c = palette_for(dark, contrast)
                self.assertNotEqual(c['danger'], c['accent'])


if __name__ == '__main__':
    unittest.main()
