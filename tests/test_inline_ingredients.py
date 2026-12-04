"""{ingredientes_linha}: the ingredients in one line, separated by commas, never with the
CONFERIR LISTA warning, in the preview and in the Word document."""

import tempfile
import unittest
from pathlib import Path

from docx import Document

from receitas.documents.template import render, render_text
from receitas.documents.templates import WILDCARD_NAMES, default_template, plain
from receitas.documents.updater import ingredient_line
from receitas.documents.variables import RESERVED, check_name
from receitas.documents.writer import save_document

RECIPE = {
    'id': 'abcdefghijk',
    'name': 'Bolo simples',
    'channel': 'Canal Exemplo',
    'ingredients': 'Massa:\n- 3 ovos\n• Duas colheres de açúcar,\n\n7g de fermento.\nCobertura:\n100 g de chocolate',
    'approved': True,
}


def template(*lines):
    data = default_template()
    data['sections'] = [plain('text', line) for line in lines]
    return data


class InlineIngredientsTests(unittest.TestCase):
    def test_one_line_separated_by_commas(self):
        self.assertEqual(
            ingredient_line(RECIPE['ingredients']),
            '3 ovos, duas colheres de açúcar, 7g de fermento, 100 g de chocolate',
        )
        self.assertEqual(ingredient_line(''), '')

    def test_never_the_warning(self):
        text = render_text(
            RECIPE,
            template('{titulo}', 'Você vai precisar de: {ingredientes_linha}.', '{ingredientes}'),
            '2026-05-10',
            warning=True,
        )
        line = next(t for t in text.split('\n') if t.startswith('Você vai precisar'))
        self.assertEqual(
            line, 'Você vai precisar de: 3 ovos, duas colheres de açúcar, 7g de fermento, 100 g de chocolate.'
        )
        self.assertIn('CONFERIR LISTA', text)  # the list itself still warns
        self.assertNotIn('CONFERIR', line)

    def test_empty_list_leaves_the_line_out(self):
        text = render_text(
            dict(RECIPE, ingredients=''),
            template('{titulo}', 'Leva: {ingredientes_linha}', '{ingredientes}'),
            '2026-05-10',
        )
        self.assertNotIn('Leva:', text)

    def test_it_is_a_magic_word_not_a_variable_name(self):
        self.assertIn('{ingredientes_linha}', WILDCARD_NAMES)
        self.assertIn('ingredientes_linha', RESERVED)
        with self.assertRaises(ValueError):
            check_name('ingredientes_linha')

    def test_works_inside_her_variables(self):
        paragraphs = render(
            RECIPE,
            template('{intro}', '{ingredientes}'),
            '2026-05-10',
            variables={'{intro}': 'Hoje: {ingredientes_linha}'},
        )
        self.assertTrue(paragraphs[0].text.startswith('Hoje: 3 ovos, duas colheres'))

    def test_word_document(self):
        with tempfile.TemporaryDirectory() as d:
            path = save_document(
                RECIPE,
                template('{titulo}', 'Ingredientes: {ingredientes_linha}', '{ingredientes}'),
                '2026-05-10',
                d,
                automatic=True,
            )
            texts = [p.text for p in Document(path).paragraphs]
        self.assertIn(
            'Ingredientes: 3 ovos, duas colheres de açúcar, 7g de fermento, 100 g de chocolate', texts
        )
        self.assertTrue(Path(path).name.endswith('.docx'))


if __name__ == '__main__':
    unittest.main()
