"""Write every file that has the program's icon.

    python scripts/make_icon.py            # write the files
    python scripts/make_icon.py --preview sheet.png

The drawing itself is in ``receitas/ui/app_icon.py``, because the running program draws it too, in the
colours of the theme in use. The files have the light theme's colours; the site's follow the site's.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from receitas.ui import app_icon  # noqa: E402 - found through the line above
from receitas.ui.theme.palette import palette_for  # noqa: E402

COLORS = palette_for(dark=False)
TONES = app_icon.tones(COLORS)
# Windows asks for 16 and 32 at 100 %, 20 and 40 at 125 %, 24 and 48 at 150 %.
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICNS_SIZES = (16, 32, 64, 128, 256, 512, 1024)  # Pillow files 32 as 16@2x, 64 as 32@2x, and so on


def picture(size: int) -> Image.Image:
    """The icon at ``size`` pixels, in the colours of the files."""
    return app_icon.picture(size, TONES)


def site_colors(root: Path = ROOT) -> tuple[app_icon.Tones, app_icon.Tones]:
    """The icon's colours on the site, light and dark: its own ``--plum`` and ``--accent-ink``."""
    css = (root / 'docs' / 'styles.css').read_text(encoding='utf-8')
    found = [re.findall(rf'--{name}: (#[0-9a-f]{{6}});', css) for name in ('plum', 'accent-ink')]
    return app_icon.Tones(found[0][0], found[1][0]), app_icon.Tones(found[0][1], found[1][1])


def favicon(root: Path = ROOT) -> str:
    """The browser tab's icon: light or dark, like the visitor's computer."""

    def rules(tones: app_icon.Tones) -> str:
        return f'.mark-back{{fill:{tones.back}}}.mark-card{{fill:{tones.card}}}'

    light, dark = site_colors(root)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {app_icon.BOARD} {app_icon.BOARD}"><style>'
        f'{rules(light)}@media (prefers-color-scheme:dark){{{rules(dark)}}}</style>'
        # Tabs are 16 pixels wide, or 32 on sharp screens: the simpler drawing reads best in both.
        f'{app_icon.svg_shapes(16)}</svg>\n'
    )


def site_symbol() -> str:
    """The icon inside the site's page (``<use href="#i-mark"/>``), coloured by ``styles.css``."""
    return f'<symbol id="i-mark" viewBox="0 0 {app_icon.BOARD} {app_icon.BOARD}">{app_icon.svg_shapes(256)}</symbol>'


def write_all(root: Path = ROOT) -> list[Path]:
    """Write every icon file; returns their paths."""
    app, site, installer = root / 'receitas', root / 'docs', root / 'installer'
    ico = [picture(s) for s in ICO_SIZES]
    ico[-1].save(app / 'Receitas.ico', sizes=[(s, s) for s in ICO_SIZES], append_images=ico[:-1])
    icns = [app_icon.for_dock(s, TONES) for s in ICNS_SIZES]
    icns[-1].save(installer / 'macos' / 'Esquematizador.icns', append_images=icns[:-1])
    picture(512).save(app / 'icon.png', optimize=True)
    picture(192).save(site / 'icon.png', optimize=True)
    # Apple rounds the corners itself: a full square, with no transparent corners.
    square = Image.new('RGBA', (180, 180), TONES.back)
    square.alpha_composite(picture(180))
    square.convert('RGB').save(site / 'apple-touch-icon.png', optimize=True)
    (site / 'favicon.svg').write_text(favicon(root), encoding='utf-8')
    page = site / 'index.html'
    html = page.read_text(encoding='utf-8')
    html = re.sub(r'<symbol id="i-mark".*?</symbol>', lambda _: site_symbol(), html, flags=re.S)
    page.write_text(html, encoding='utf-8')
    return [
        app / 'Receitas.ico',
        app / 'icon.png',
        installer / 'macos' / 'Esquematizador.icns',
        *(site / name for name in ('icon.png', 'apple-touch-icon.png', 'favicon.svg', 'index.html')),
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
        tall = Image.new('RGB', (width, height), COLORS['pale'])
        mark = picture(round(width * 0.56))
        tall.paste(mark, ((width - mark.width) // 2, round(height * 0.4 - mark.height / 2)), mark)
        tall.save(folder / f'grande-{width}.bmp')
    return folder


def preview(target: Path) -> None:
    """A sheet with the icon at 16, 32, 64 and 256 pixels in the light and dark themes."""
    sizes = (16, 24, 32, 48, 64, 128, 256)
    sheet = Image.new('RGB', (1180, 1080), '#ffffff')
    for row, dark in enumerate((False, True)):
        colors = palette_for(dark)
        back, tones = colors['bg'], app_icon.tones(colors)
        top = row * 540
        sheet.paste(back, (0, top, 1180, top + 540))
        x = 30
        for size in sizes:
            icon = app_icon.picture(size, tones)
            sheet.paste(icon, (x, top + 24), icon)
            x += size + 34
        x = 30
        for size, zoom in ((16, 13), (24, 9), (32, 7), (48, 5)):
            icon = app_icon.picture(size, tones)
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
