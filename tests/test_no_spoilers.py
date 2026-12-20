"""The special-week decorations are a surprise: no user-facing doc or guide may describe them."""

import re
import unittest
from pathlib import Path

from receitas.ui.dialogs import GUIDE

ROOT = Path(__file__).resolve().parent.parent
SPOILERS = re.compile(
    r'natal|ano novo|p[aá]scoa|dia das m[aã]es|junina|datas especiais|enfeite|luzinha|bandeirinha|ovinho',
    re.IGNORECASE,
)
# In the documents (not the code, where a setting may be called ``seasonal_themes_off``), English
# hints count too: the README and docs/ are read by anyone.
ENGLISH = re.compile(r'season|special[ -]week|holiday|christmas|easter', re.IGNORECASE)
# Everything she (or anyone she shows it to) can read: the manual, the site and everything else in
# docs/, the changelog that feeds the update window, and the texts of the in-app guides and setup
# screens. (The developer notes, ARCHITECTURE.md and tests/README.md, may name them.)
USER_FACING = [
    'README.md',
    'CHANGELOG.md',
    *(
        str(p.relative_to(ROOT))
        for p in (ROOT / 'docs').glob('*')
        if p.suffix in ('.html', '.js', '.css', '.md')
    ),
    'receitas/texts.py',
    'receitas/ui/dialogs.py',
    'receitas/ui/guide.py',
    *(str(p.relative_to(ROOT)) for p in sorted((ROOT / 'receitas/ui/wizard').rglob('*.py'))),
    'receitas/ui/tutorial.py',
    *(str(p.relative_to(ROOT)) for p in (ROOT / 'receitas/ui/settings').glob('*.py')),
]


class NoSpoilers(unittest.TestCase):
    def test_docs_site_and_guides_keep_the_surprise(self):
        for name in USER_FACING:
            with self.subTest(file=name):
                text = (ROOT / name).read_text(encoding='utf-8')
                found = SPOILERS.findall(text) + ([] if name.endswith('.py') else ENGLISH.findall(text))
                self.assertEqual(found, [], name)

    def test_como_usar_guide(self):
        text = ' '.join(
            str(part) for step in GUIDE for part in (step if isinstance(step, tuple) else (step,))
        )
        self.assertIsNone(SPOILERS.search(text))

    def test_the_switch_stays_and_stays_subtle(self):
        source = (ROOT / 'receitas/ui/settings/tabs_everyday.py').read_text(encoding='utf-8')
        self.assertIn('Desativar temas especiais (não recomendado)', source)


if __name__ == '__main__':
    unittest.main()
