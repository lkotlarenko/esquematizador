"""Her own names for the parts of a template: kept, trimmed, never in the document."""

import unittest

from receitas.documents.template import SAMPLE_RECIPE, render_text
from receitas.documents.templates import MAX_SECTION_TITLE, clean_template, default_template
from receitas.ui.templates.state import section_title


class SectionTitleTests(unittest.TestCase):
    def test_kept_cleaned_and_only_in_the_list(self):
        data = default_template()
        data['name'] = 'Com nomes'
        data['sections'][0]['title'] = '  Meu   título  ' + 'x' * 80
        data['sections'][1]['title'] = 42  # damaged: ignored
        cleaned = clean_template(data)
        self.assertEqual(cleaned['sections'][0]['title'], ('Meu título ' + 'x' * 80)[:MAX_SECTION_TITLE])
        self.assertNotIn('title', cleaned['sections'][1])
        self.assertEqual(section_title(cleaned['sections'][0]), cleaned['sections'][0]['title'])
        self.assertTrue(section_title(cleaned['sections'][1]))  # automatic name
        plain = default_template()
        self.assertEqual(
            render_text(SAMPLE_RECIPE, cleaned, '2026-05-10', author='A'),
            render_text(SAMPLE_RECIPE, plain, '2026-05-10', author='A'),
        )


if __name__ == '__main__':
    unittest.main()
