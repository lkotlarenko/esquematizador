"""One arrow in the whole program: drawn (never typed), one size and one line in every direction."""

import ast
import re
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from receitas.ui import assets

UI = Path(__file__).resolve().parents[1] / 'receitas' / 'ui'
GLYPHS = re.compile('[▾▼▲▴▸►◂◀›‹⌄⌃↑↓↗⋮]')
PROSE = {'tutorial.py'}  # its text shows the reader what the dots look like


def words_on_controls(tree):
    """Every text given to a widget (``text=``, ``label=``) or written in a list of them."""
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg in ('text', 'label'):
            for part in ast.walk(node.value):
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    yield part.lineno, part.value


class OneArrow(unittest.TestCase):
    def test_no_arrow_is_typed(self):
        for path in sorted(UI.rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for line, text in words_on_controls(tree):
                self.assertFalse(
                    text.rstrip().endswith('→') or text.strip() == '→', f'{path.name}:{line}: {text!r}'
                )
                if path.name not in PROSE:
                    self.assertIsNone(GLYPHS.search(text), f'{path.name}:{line}: {text!r}')

    def test_no_system_menu_with_its_own_arrows(self):
        for path in sorted(UI.rglob('*.py')):
            code = path.read_text(encoding='utf-8')
            old = re.search(
                r'\btk\.(Menu|OptionMenu|Spinbox|Menubutton)\(|ttk\.(Menubutton|OptionMenu)\(', code
            )
            self.assertIsNone(old, f"{path.name}: use MenuPanel or the app's own styles")

    def test_the_four_directions_are_the_same_drawing(self):
        for size in (16, 24, 32):
            down = assets.icon('chevron_down', size, '#333333').getchannel('A')
            turns = {
                'chevron_up': Image.Transpose.ROTATE_180,
                'chevron_left': Image.Transpose.ROTATE_270,
                'chevron_right': Image.Transpose.ROTATE_90,
            }
            for name, turn in turns.items():
                other = assets.icon(name, size, '#333333').getchannel('A')
                self.assertIsNone(ImageChops.difference(down.transpose(turn), other).getbbox(), (name, size))

    def test_the_arrow_is_centred_and_crisp(self):
        box = assets.icon('chevron_down', 48, '#333333').getchannel('A').getbbox()
        left, top, right, bottom = box
        self.assertLessEqual(abs((left + right) / 2 - 24), 1)
        self.assertLessEqual(abs((top + bottom) / 2 - 24), 1)
        strongest = assets.icon('chevron_down', 16, '#333333').getchannel('A').getextrema()[1]
        self.assertGreater(strongest, 200, 'a solid line even at the smallest size')


if __name__ == '__main__':
    unittest.main()
