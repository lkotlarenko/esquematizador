"""Everything the person using the app can read must be free of technical jargon."""

import ast
import re
import unittest
from pathlib import Path

from receitas.errors import CATALOG, AppError, describe, technical_details

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / 'receitas'

# Written for the AI model or for Windows itself, never displayed.
NOT_USER_FACING = {'domain/prompts.py'}

JARGON = [
    re.compile(r'\bHTTPS?\b'),
    re.compile(r'\bJSON\b'),
    re.compile(r'\bAPI\b'),
    re.compile(r'\bOAuth\b', re.I),
    re.compile(r'\btrace(back|log)\b', re.I),
    re.compile(r'\bexcept(ion|ions)?\b', re.I),
    re.compile(r'\btime-?out\b', re.I),
    re.compile(r'\brate[ -]?limit\b', re.I),
    re.compile(r'\b(erro|código|code|status)\s*\d{3}\b', re.I),
    re.compile(r'\b[45]\d\d\b(?![\d.,/x])'),
    re.compile(r'runtime\.log|startup\.log|install\.log'),
    re.compile(r'\bprompt\b', re.I),
    re.compile(r'\bschema\b', re.I),
    # Everyday developer words that mean nothing to her (v3.21): plain Portuguese instead,
    # e.g. "código de acesso" for an API key. Exact button names on another website go through
    # ``on_site`` (or the welcome guide's ``clicks``) and are allowed there.
    re.compile(r'\bchaves?\b(?!-)', re.I),
    re.compile(r'\btokens?\b', re.I),
    re.compile(r'\bcredenciais\b|\bcredencial\b', re.I),
    re.compile(r'\bautentica\w*', re.I),
    re.compile(r'\bcache\b', re.I),
    re.compile(r'\bwildcards?\b|\bcuringas?\b', re.I),
    re.compile(r'\bbackups?\b', re.I),
    re.compile(r'\bsync\b|\bsincroniza\w*', re.I),
    re.compile(r'\buploads?\b|\bdownloads?\b', re.I),
    re.compile(r'\blog-?in\b|\blogar\b', re.I),
    re.compile(r'\.zip\b|\bZIP\b'),
    re.compile(r'\byt-dlp\b', re.I),
    re.compile(r'\bIA\b'),
    re.compile(r'\bURL\b', re.I),
    re.compile(r'\bservidor(es)?\b', re.I),
    re.compile(r'\bdiret[óo]rios?\b', re.I),
]


def user_strings(path):
    """String literals that could reach the screen (skips docstrings, URLs and technical details)."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    skip = set()
    for node in ast.walk(tree):
        # Docstrings
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            body = getattr(node, 'body', [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                skip.add(id(body[0].value))
        # Technical details travel apart from the friendly text.
        if isinstance(node, ast.keyword) and node.arg == 'detail':
            skip.update(id(n) for n in ast.walk(node.value))
        # Labels quoted exactly as another website shows them (wizard instructions).
        if isinstance(node, ast.Call) and getattr(node.func, 'id', getattr(node.func, 'attr', '')) in (
            'on_site',
            'clicks',
        ):
            skip.update(id(n) for n in ast.walk(node))
        # A technical detail kept in a variable first (``detail = f'...'``).
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'detail' for t in node.targets):
            skip.update(id(n) for n in ast.walk(node.value))
        # Log-only context labels and dictionary keys / comparisons are not displayed.
        if (
            isinstance(node, ast.Call)
            and getattr(node.func, 'id', getattr(node.func, 'attr', '')) == 'diagnostic'
        ):
            skip.update(id(n) for n in ast.walk(node))
        if isinstance(node, ast.Subscript):
            skip.update(id(n) for n in ast.walk(node.slice))
        if isinstance(node, ast.Compare):
            skip.update(id(n) for n in ast.walk(node))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            text = node.value
            if ' ' not in text.strip() or text.startswith(('http://', 'https://')):
                continue
            yield node.lineno, text


class PlainLanguageTests(unittest.TestCase):
    def test_no_jargon_in_user_facing_text(self):
        hits = []
        for path in sorted(PACKAGE.rglob('*.py')):
            rel = path.relative_to(PACKAGE).as_posix()
            if rel in NOT_USER_FACING:
                continue
            for line, text in user_strings(path):
                for pattern in JARGON:
                    if pattern.search(text):
                        hits.append(f'{rel}:{line}: {text[:90]!r}')
                        break
        self.assertEqual(hits, [], 'Technical words in user-facing text:\n' + '\n'.join(hits))

    def test_every_explanation_has_three_plain_answers(self):
        for kind, friendly in CATALOG.items():
            with self.subTest(kind=kind):
                self.assertTrue(friendly.title and friendly.what and friendly.why and friendly.short)
                self.assertTrue(1 <= len(friendly.steps) <= 3, 'one to three simple steps')
                self.assertTrue(friendly.what.endswith('.') and friendly.why.endswith('.'))

    def test_unknown_kind_falls_back_gently(self):
        self.assertEqual(describe('nonsense'), CATALOG['unexpected'])
        err = AppError('nonsense', detail='status 418')
        self.assertEqual(err.kind, 'unexpected')
        self.assertEqual(str(err), CATALOG['unexpected'].short)
        self.assertNotIn('418', str(err))
        self.assertIn('418', technical_details(err))

    def test_custom_message_keeps_kind(self):
        err = AppError('drive_conflict', message='Há duas pastas com o mesmo nome.')
        self.assertEqual(str(err), 'Há duas pastas com o mesmo nome.')
        self.assertEqual(err.friendly.title, CATALOG['drive_conflict'].title)
