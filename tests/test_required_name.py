"""One name, always present: it signs every recipe and greets her on the home screen."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from docx import Document

from receitas.config.defaults import DEFAULTS
from receitas.config.schema import clean_settings
from receitas.config.store import ConfigStore
from receitas.config.validation import NAME_REQUIRED, SetupError, required_name, save_configuration
from receitas.documents.writer import save_document
from receitas.domain import seasons
from receitas.domain.parsing import parse_email
from receitas.errors import describe


class RequiredName(unittest.TestCase):
    def test_empty_name_is_refused_with_a_plain_reason(self):
        for value in ('', '   ', '\t'):
            with self.assertRaises(SetupError) as caught:
                required_name(value)
            self.assertEqual(str(caught.exception), NAME_REQUIRED)
        self.assertIn('final de cada receita', NAME_REQUIRED)
        self.assertIn('saudação', NAME_REQUIRED)
        self.assertEqual(required_name('  Ana Souza '), 'Ana Souza')

    def test_saving_settings_without_a_name_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            app = SimpleNamespace(
                store=ConfigStore(Path(d)), settings={'author': 'Antes'}, local_keys={}, keys={}
            )
            with self.assertRaises(SetupError):
                save_configuration(app, dict(DEFAULTS, author='  ', output=d), {})
            self.assertEqual(app.settings, {'author': 'Antes'})
            self.assertFalse(app.store.path.exists())
            save_configuration(app, dict(DEFAULTS, author='Ana Souza', output=d), {})
            self.assertEqual(app.settings['author'], 'Ana Souza')

    def test_the_old_greeting_name_becomes_the_name_when_it_was_empty(self):
        moved = clean_settings(dict(DEFAULTS, author='', nickname='Ana'))
        self.assertEqual(moved['author'], 'Ana')
        self.assertNotIn('nickname', moved)
        kept = clean_settings(dict(DEFAULTS, author='Maria Souza', nickname='Ana'))
        self.assertEqual(kept['author'], 'Maria Souza')
        self.assertNotIn('nickname', DEFAULTS)

    def test_greeting_and_document_use_the_same_name(self):
        settings = dict(DEFAULTS, author='ana souza')
        self.assertEqual(seasons.display_name(settings), 'Ana')
        row = parse_email('https://youtu.be/Abc123xyz_0 (Bolo)')[0][0]
        row.update(ingredients='2 ovos', status='grounded', approved=True, channel='Canal')
        with tempfile.TemporaryDirectory() as d:
            path = save_document(row, None, '2026-12-01', d, author=settings['author'])
            text = '\n'.join(p.text for p in Document(path).paragraphs)
        self.assertIn('Receita escrita por ana souza', text)

    def test_missing_name_has_a_calm_explanation(self):
        f = describe('name_missing')
        self.assertTrue(f.what and f.why and f.steps)
        self.assertIn('Configurações', f.steps[0])


if __name__ == '__main__':
    unittest.main()
