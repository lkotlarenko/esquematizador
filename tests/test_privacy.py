"""Guard against personal data creeping back into the repository.

Forbidden words are stored only as SHA-256 hashes, so this file does not
contain the very names it protects against.
"""

import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = {
    '8587bebbd444af541001e7517e20313ecc1b7ce602845601bbeca446df5ca1ff',
    '2de1f114d0be91b376d75408181db3946ffe88c1811bf54d5ebc7b34eeb169c4',
    '1c0b78f5409512d7d91ac065f5dc1c59892453e5505b9469fe61a6bafbefbc58',
    'ed7d5135eb6c402cc962fb593226a7700f84a028ea200627dd61f37eb3327334',
    '38d304ce81cfb10aeeeb16f2380d783c91895fb50e9102ab698473fd957a82e3',
    '054554887ec95ee45926fbb62ffdc192e065eb36d99a243fb54467c1f930e13a',
    'bc584c4c88526b4e747939588167b6657b4fab9e946284427858b67d4a0ec8f9',
}
SKIP_DIRS = {
    '.git',
    '.venv',
    'venv',
    'dist',
    'build',
    '__pycache__',
    '.pytest_cache',
    '.ruff_cache',
    '.claude',
    'dont-commit',
}
TEXT_SUFFIXES = {
    '.py',
    '.md',
    '.txt',
    '.json',
    '.bat',
    '.sh',
    '.yml',
    '.yaml',
    '.toml',
    '.cfg',
    '.ini',
    '',
    '.html',
    '.css',
    '.js',
    '.iss',
    '.spec',
    '.desktop',
}
LOCAL_PATH = re.compile(r'(/home/[a-z_][\w.-]*/|/Users/[A-Za-z][\w.-]*/|[A-Za-z]:\\+Users\\+[A-Za-z])')


def text_files():
    for path in ROOT.rglob('*'):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts) or not path.is_file():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name == '.gitignore':
            yield rel, path.read_text(encoding='utf-8', errors='ignore')


class PrivacyTests(unittest.TestCase):
    def test_no_forbidden_words(self):
        hits = []
        for rel, text in text_files():
            for word in set(re.findall(r'\w+', text.lower())):
                if hashlib.sha256(word.encode()).hexdigest() in FORBIDDEN:
                    hits.append(str(rel))
        self.assertEqual(sorted(set(hits)), [], 'Personal or site-specific data found')

    def test_no_local_machine_paths(self):
        hits = [str(rel) for rel, text in text_files() if LOCAL_PATH.search(text)]
        self.assertEqual(hits, [], 'Local machine paths found')


class CreditLine(unittest.TestCase):
    NEW = 'Criado com 💜 pela Elly'

    def test_the_new_credit_is_used_everywhere_it_appears(self):
        from receitas.texts import CREDIT

        self.assertEqual(CREDIT, self.NEW)
        for name in ('README.md', 'docs/index.html'):
            self.assertIn(self.NEW, (ROOT / name).read_text(encoding='utf-8'), name)

    def test_no_old_credit_variants_are_left(self):
        old = re.compile(r'Criado com\s*(❤️|❤|♥)\s*por Elly|Criado com 💜 por Elly')
        this_file = Path(__file__).resolve().relative_to(ROOT)
        hits = [str(rel) for rel, text in text_files() if rel != this_file and old.search(text)]
        self.assertEqual(hits, [], 'old credit line found')
