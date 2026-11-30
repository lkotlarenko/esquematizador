import tempfile
import unittest

from docx import Document

from receitas.documents.templates import default_template
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.domain.review import eligible_for_export, needs_warning


class Automatic(unittest.TestCase):
    def recipe(self, status, ingredients='2 ovos', **kw):
        r = parse_email('https://youtu.be/Abc123xyz_0 (Bolo de limão)')[0][0]
        r.update(
            status=status, extraction_status=status, ingredients=ingredients, channel='Canal de teste', **kw
        )
        return r

    def render(self, r):
        with tempfile.TemporaryDirectory() as d:
            f = save_document(r, default_template(), '2026-11-25', d, automatic=True)
            return Document(f).paragraphs

    def test_grounded_no_warning(self):
        r = self.recipe('grounded')
        self.assertFalse(needs_warning(r))
        self.assertNotIn('CONFERIR LISTA:', [p.text for p in self.render(r)])
        self.assertFalse(r['approved'])

    def test_uncertain_warning_before_ingredients(self):
        r = self.recipe('review')
        paragraphs = self.render(r)
        txt = [p.text for p in paragraphs]
        i = txt.index('CONFERIR LISTA:')
        self.assertEqual(txt[i + 1], '2 ovos')
        self.assertTrue(paragraphs[i].runs[0].bold)

    def test_empty_warning(self):
        r = self.recipe('review', '')
        txt = [p.text for p in self.render(r)]
        self.assertIn('CONFERIR LISTA:', txt)
        self.assertEqual(txt[txt.index('CONFERIR LISTA:') + 1], '')

    def test_missing_metadata(self):
        r = self.recipe('error', '')
        r.update(name='', channel='')
        txt = '\n'.join(p.text for p in self.render(r))
        self.assertIn('[Canal não identificado]', txt)
        self.assertIn('CONFERIR LISTA:', txt)

    def test_pending_not_exported(self):
        self.assertFalse(eligible_for_export(self.recipe('pending'), True))

    def test_manual_mode_no_bypass(self):
        self.assertFalse(eligible_for_export(self.recipe('grounded'), False))

    def test_save_error_can_retry(self):
        r = self.recipe('review')
        r['status'] = 'save_error'
        self.assertTrue(eligible_for_export(r, True))
        self.assertTrue(needs_warning(r))

    def test_saved_not_duplicated(self):
        r = self.recipe('grounded')
        r['file'] = 'test.docx'
        self.assertFalse(eligible_for_export(r, True))

    def test_approved_clears_warning(self):
        r = self.recipe('review')
        r['approved'] = True
        self.assertFalse(needs_warning(r))
        self.assertNotIn('CONFERIR LISTA:', [p.text for p in self.render(r)])

    def test_grounded_missing_ingredient_warns(self):
        self.assertTrue(needs_warning(self.recipe('grounded', '')))
