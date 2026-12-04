"""Guides, docs and the website agree on where things are (3.11 audit).

"Seu nome" (the greeting and the recipe author) lives in the welcome guide and in
Configurações → Aparência since 3.9.1; nothing may still send her to Rotina for it.
"""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME_AND_ROTINA = re.compile(r'(?i)nome[^.\n]{0,80}Rotina|Rotina[^.\n]{0,60}\bnome\b')
USER_FACING = [
    'README.md',
    'PRIVACY.md',
    'docs/index.html',
    'installer/windows/privacidade.txt',
    *(str(p.relative_to(ROOT)) for p in (ROOT / 'receitas').rglob('*.py')),
]


def strings(path):
    """Text the person can read: string literals in code, everything in the other files."""
    text = (ROOT / path).read_text(encoding='utf-8')
    if not path.endswith('.py'):
        return [text]
    return [
        n.value for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


class WhereTheNameLives(unittest.TestCase):
    def test_nothing_sends_her_to_rotina_for_the_name(self):
        for path in USER_FACING:
            for text in strings(path):
                with self.subTest(file=path):
                    self.assertIsNone(NAME_AND_ROTINA.search(text), text[:200])

    def test_the_guides_say_where_it_is(self):
        from receitas.documents.templates import WILDCARDS
        from receitas.ui.dialogs import GUIDE
        from receitas.ui.tutorial import STEPS

        guide = ' '.join(body for _, body in GUIDE)
        self.assertIn('Seu nome fica em Configurações → Aparência', guide)
        self.assertIn(
            'Configurações → Aparência', next(help for key, _, help in WILDCARDS if key == '{autor}')
        )
        self.assertIn('Configurações → Aparência', ' '.join(body for _, _, body in STEPS))
        for doc in ('README.md', 'docs/index.html'):
            self.assertIn('Configurações → Aparência', (ROOT / doc).read_text(encoding='utf-8'))

    def test_the_modelo_padrao_is_described_as_it_is(self):
        from receitas.ui.dialogs import GUIDE

        guide = ' '.join(body for _, body in GUIDE)
        for text in (
            guide,
            (ROOT / 'README.md').read_text(encoding='utf-8'),
            (ROOT / 'docs/index.html').read_text(encoding='utf-8'),
        ):
            self.assertIn('Calibri', text)
            self.assertIn('Receita escrita por', text)

    def test_docs_describe_the_installer_handoff_not_a_hidden_helper(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertNotIn('hidden PowerShell', readme)
        self.assertIn('/UPDATE=1', readme)
        self.assertNotIn('/SILENT', readme)


if __name__ == '__main__':
    unittest.main()
