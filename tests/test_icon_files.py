"""The program's icon: every file is there, with every size, and is the drawing in receitas/ui/app_icon.py."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageStat

from receitas.ui import app_icon
from receitas.ui.menu_panel import contrast
from receitas.ui.theme.palette import SEASON_PALETTES, palette_for, seasonal_palette

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('make_icon', ROOT / 'scripts' / 'make_icon.py')
make_icon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_icon)


def on_white(img):
    page = Image.new('RGB', img.size, 'white')
    page.paste(img, mask=img.convert('RGBA').getchannel('A'))
    return page


class IconFiles(unittest.TestCase):
    def same(self, one, other):
        """Alike to the eye (another Pillow version may round an edge pixel differently)."""
        self.assertEqual(one.size, other.size)
        difference = ImageStat.Stat(ImageChops.difference(on_white(one), on_white(other))).mean
        self.assertLess(max(difference), 1.5)

    def test_windows_file_has_every_size_drawn_for_it(self):
        with Image.open(ROOT / 'receitas' / 'Receitas.ico') as ico:
            self.assertEqual(ico.info['sizes'], {(s, s) for s in make_icon.ICO_SIZES})
            for size in make_icon.ICO_SIZES:
                with self.subTest(size=size):
                    ico.size = (size, size)
                    ico.load()
                    self.same(ico.convert('RGBA'), make_icon.picture(size))

    def test_mac_file_has_the_retina_sizes(self):
        with Image.open(ROOT / 'installer' / 'macos' / 'Esquematizador.icns') as icns:
            pixels = {w * scale for w, _, scale in icns.info['sizes']}
        self.assertEqual(pixels, {32, 64, 128, 256, 512, 1024})

    def test_linux_and_site_files(self):
        for name, size in (('receitas/icon.png', 512), ('docs/icon.png', 192)):
            with self.subTest(name=name), Image.open(ROOT / name) as img:
                self.same(img.convert('RGBA'), make_icon.picture(size))
        with Image.open(ROOT / 'docs' / 'apple-touch-icon.png') as touch:
            self.assertEqual((touch.size, touch.mode), ((180, 180), 'RGB'))  # Apple rounds it itself
            self.assertEqual(touch.getpixel((0, 0)), touch.getpixel((90, 8)))

    def test_site_uses_them(self):
        page = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')
        for link in ('rel="icon" href="favicon.svg"', 'rel="apple-touch-icon" href="apple-touch-icon.png"'):
            self.assertIn(link, page)
        self.assertIn(make_icon.site_symbol(), page)
        self.assertGreaterEqual(page.count('<use href="#i-mark"/>'), 3)

    def test_the_tab_icon_follows_light_and_dark(self):
        text = (ROOT / 'docs' / 'favicon.svg').read_text(encoding='utf-8')
        self.assertEqual(text, make_icon.favicon())
        light, dark = make_icon.site_colors()
        before, after = text.split('@media (prefers-color-scheme:dark)')
        for tones, rules in ((light, before), (dark, after)):
            for color in tones:
                self.assertIn(color, rules)
        self.assertEqual(light.back, make_icon.TONES.back)  # the site's plum is the program's

    def test_colors_come_from_the_theme(self):
        """The colours of the main button in every palette, and never too close to each other."""
        for dark in (False, True):
            for strong in (False, True):
                for season in (None, *SEASON_PALETTES):
                    colors = seasonal_palette(palette_for(dark, strong), season, dark)
                    tones = app_icon.tones(colors)
                    self.assertEqual(tones, (colors['accent'], colors['accent_ink']))
                    self.assertGreaterEqual(contrast(*tones), 4.5)
                    icon = app_icon.picture(32, tones).convert('RGB')
                    self.assertEqual('#{:02x}{:02x}{:02x}'.format(*icon.getpixel((2, 16))), tones.back)
                    self.assertEqual('#{:02x}{:02x}{:02x}'.format(*icon.getpixel((9, 24))), tones.card)

    def test_sharp_at_the_sizes_windows_uses(self):
        """The card's straight sides fall between two pixels, never across one."""
        back, card = (ImageColor.getrgb(c) for c in make_icon.TONES)
        for size in (16, 20, 24, 32, 40, 48, 64):
            icon = make_icon.picture(size).convert('RGB')
            line = [icon.getpixel((x, round(size * 0.66))) for x in range(size)]
            with self.subTest(size=size):
                self.assertEqual(set(line[: size * 5 // 16]), {back, card})  # up to the heart
                self.assertEqual(
                    line[: size * 5 // 16], line[: -(size * 5 // 16) - 1 : -1]
                )  # and it sits in the middle

    def test_the_heart_reads_at_sixteen_pixels(self):
        small = make_icon.picture(16).convert('L')
        dark, light = small.crop((4, 6, 12, 13)).getextrema()
        self.assertLess(dark, 110)
        self.assertGreater(light, 245)

    def test_installer_pictures(self):
        with tempfile.TemporaryDirectory() as folder:
            made = make_icon.write_wizard(Path(folder))
            sizes = {p.name: Image.open(p).size for p in made.iterdir()}
        self.assertEqual(sizes['pequena-55.bmp'], (55, 55))
        self.assertEqual(sizes['grande-328.bmp'], (328, 628))
        script = (ROOT / 'installer' / 'windows' / 'esquematizador.iss').read_text(encoding='utf-8-sig')
        self.assertIn('WizardSmallImageFile={#WizardPictures}\\pequena-*.bmp', script)
        self.assertIn('WizardImageFile={#WizardPictures}\\grande-*.bmp', script)


if __name__ == '__main__':
    unittest.main()
