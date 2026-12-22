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
# screens. The developer notes are on GitHub too: they may list a file's name, nothing more.
USER_FACING = [
    'README.md',
    'CHANGELOG.md',
    'ARCHITECTURE.md',
    'CONTRIBUTING.md',
    'SECURITY.md',
    'PRIVACY.md',
    'tests/README.md',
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
                text = re.sub(r'`?\b\w+\.py\b`?', '', text)  # a file's name in a list of files
                found = SPOILERS.findall(text) + ([] if name.endswith('.py') else ENGLISH.findall(text))
                self.assertEqual(found, [], name)

    def test_como_usar_guide(self):
        text = ' '.join(
            str(part) for step in GUIDE for part in (step if isinstance(step, tuple) else (step,))
        )
        self.assertIsNone(SPOILERS.search(text))

    def test_release_notes_keep_the_surprise(self):
        # The release page and the in-app update window show this version's changelog section;
        # the commit titles listed after it must not tell either.
        import importlib.util
        import subprocess

        spec = importlib.util.spec_from_file_location('release_script', ROOT / 'scripts' / 'release.py')
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        notes = script.notes_for(script.current_version()) or ''
        self.assertEqual(SPOILERS.findall(notes) + ENGLISH.findall(notes), [])
        try:
            titles = subprocess.run(
                ['git', 'log', '-30', '--format=%s'], cwd=ROOT, capture_output=True, text=True, timeout=20
            ).stdout
        except (OSError, subprocess.SubprocessError):
            titles = ''
        self.assertEqual(SPOILERS.findall(titles), [], 'a recent commit title names a special week')

    def test_the_switch_stays_and_stays_subtle(self):
        source = (ROOT / 'receitas/ui/settings/tabs_everyday.py').read_text(encoding='utf-8')
        self.assertIn('Desativar temas especiais (não recomendado)', source)


if __name__ == '__main__':
    unittest.main()
