"""The program's icon: every file is there, with every size, and is the drawing in scripts/make_icon.py."""

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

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
        for name, size in (('icon.svg', 256), ('favicon.svg', 32)):
            self.assertEqual((ROOT / 'docs' / name).read_text(encoding='utf-8'), make_icon.svg(size))

    def test_site_uses_them(self):
        page = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')
        for link in ('rel="icon" href="favicon.svg"', 'rel="apple-touch-icon" href="apple-touch-icon.png"'):
            self.assertIn(link, page)
        self.assertGreaterEqual(len(re.findall(r'<img src="icon\.svg"', page)), 3)

    def test_the_check_mark_reads_at_sixteen_pixels(self):
        """The violet mark on the white page keeps a strong contrast in the smallest size."""
        small = on_white(make_icon.picture(16)).convert('L')
        page = small.crop((5, 8, 12, 13))  # the page below the hat
        dark, light = page.getextrema()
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
