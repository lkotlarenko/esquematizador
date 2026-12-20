"""{ingredientes_linha}: the ingredients in one line, separated by commas, never with the
CONFERIR LISTA warning, in the preview and in the Word document."""

import tempfile
import unittest
from pathlib import Path

from docx import Document

from receitas.documents.template import render, render_text
from receitas.documents.templates import WILDCARD_NAMES, default_template, plain
from receitas.documents.variables import RESERVED, check_name
from receitas.documents.writer import save_document
from receitas.domain.names import inline_items, join_line

RECIPE = {
    'id': 'abcdefghijk',
    'name': 'Bolo simples',
    'channel': 'Canal Exemplo',
    'ingredients': 'Massa:\n- 3 ovos\n• Duas colheres de açúcar,\n\n7g de fermento.\nCobertura:\n100 g de chocolate',
    'approved': True,
}


def ingredient_line(text):
    """{ingredientes_linha} with the measures: the reading the documents use."""
    return join_line(inline_items(text))


WITH_MEASURES = {'inline_without_quantities': False}  # the option off: the line keeps the measures


def template(*lines):
    data = default_template()
    data['sections'] = [plain('text', line) for line in lines]
    return data


class InlineIngredientsTests(unittest.TestCase):
    def test_one_line_separated_by_commas(self):
        self.assertEqual(
            ingredient_line(RECIPE['ingredients']),
            'massa: 3 ovos, duas colheres de açúcar, 7g de fermento; cobertura: 100 g de chocolate',
        )
        self.assertEqual(ingredient_line('2 ovos\n1 xícara de leite'), '2 ovos, 1 xícara de leite')
        self.assertEqual(ingredient_line(''), '')

    def test_never_the_warning(self):
        text = render_text(
            RECIPE,
            template('{titulo}', 'Você vai precisar de: {ingredientes_linha}.', '{ingredientes}'),
            '2026-05-10',
            warning=True,
            brand=WITH_MEASURES,
        )
        line = next(t for t in text.split('\n') if t.startswith('Você vai precisar'))
        self.assertEqual(
            line,
            'Você vai precisar de: massa: 3 ovos, duas colheres de açúcar, 7g de fermento; cobertura: 100 g de chocolate.',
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
            brand=WITH_MEASURES,
            variables={'{intro}': 'Hoje: {ingredientes_linha}'},
        )
        self.assertTrue(paragraphs[0].text.startswith('Hoje: massa: 3 ovos, duas colheres'))

    def test_word_document(self):
        with tempfile.TemporaryDirectory() as d:
            path = save_document(
                RECIPE,
                template('{titulo}', 'Ingredientes: {ingredientes_linha}', '{ingredientes}'),
                '2026-05-10',
                d,
                automatic=True,
                brand=WITH_MEASURES,
            )
            texts = [p.text for p in Document(path).paragraphs]
        self.assertIn(
            'Ingredientes: massa: 3 ovos, duas colheres de açúcar, 7g de fermento; cobertura: 100 g de chocolate',
            texts,
        )
        self.assertTrue(Path(path).name.endswith('.docx'))


class PartsTests(unittest.TestCase):
    """Recipes in parts (Massa:, Frango:): never flattened, never mixed between parts."""

    SOURCE = 'Ingredientes:\nMassa:\n2 ovos\n1 xícara de farinha\n🍗 Frango:\n500 g de peito de frango\nsal a gosto'

    def test_headings_come_back_in_order_even_when_the_reading_skips_them(self):
        from receitas.domain.extraction import validate_selection

        raw = {
            'status': 'encontrada',
            'items': [
                {'line': 3, 'quote': '2 ovos'},
                {'line': 4, 'quote': '1 xícara de farinha'},
                {'line': 6, 'quote': '500 g de peito de frango'},
                {'line': 7, 'quote': 'sal a gosto'},
            ],
        }
        result = validate_selection(raw, self.SOURCE)
        self.assertEqual(
            result['ingredients'].splitlines(),
            ['Massa:', '2 ovos', '1 xícara de farinha', 'Frango:', '500 g de peito de frango', 'sal a gosto'],
        )

    def test_shuffle_stays_inside_each_part(self):
        import random

        from receitas.domain.audit import shuffle_result

        result = {
            'ingredients': 'Massa:\n2 ovos\n1 xícara de farinha\n3 colheres de óleo\nFrango:\n500 g de frango\nsal\npimenta',
            'evidence': [],
            'status': 'grounded',
            'note': '',
        }
        for seed in range(15):
            lines = shuffle_result(result, random.Random(seed), self.SOURCE)['ingredients'].splitlines()
            self.assertEqual(lines[0], 'Massa:')
            self.assertEqual(lines[4], 'Frango:')
            self.assertEqual(
                sorted(lines[1:4]), sorted(['2 ovos', '1 xícara de farinha', '3 colheres de óleo'])
            )
            self.assertEqual(sorted(lines[5:]), sorted(['500 g de frango', 'sal', 'pimenta']))

    def test_list_and_line_in_the_document(self):
        recipe = dict(RECIPE, ingredients='Massa:\n2 ovos\n1 xícara de farinha\nFrango:\n500 g de frango')
        paragraphs = render(
            recipe,
            template('{titulo}', 'Leva: {ingredientes_linha}', '{ingredientes}'),
            '2026-05-10',
            brand=WITH_MEASURES,
        )
        texts = [(p.text, p.role) for p in paragraphs]
        self.assertIn(('Leva: massa: 2 ovos, 1 xícara de farinha; frango: 500 g de frango', 'text'), texts)
        listed = [t for t, role in texts if role in ('item', 'text')][2:]
        self.assertEqual(listed, ['massa:', '2 ovos', '1 xícara de farinha', 'frango:', '500 g de frango'])
        roles = dict(texts)
        self.assertEqual(roles['massa:'], 'text')  # a heading, not a bullet
        self.assertEqual(roles['2 ovos'], 'item')

    def test_heading_rule(self):
        from receitas.domain.parts import is_heading, is_part

        for text in (
            'Massa:',
            'Frango:',
            '🍗 Frango:',
            'Para o molho:',
            'Molho branco:',
            'Recheio',
            'Ingredientes:',
        ):
            self.assertTrue(is_heading(text), text)
        for text in (
            '2 ovos',
            'sal a gosto',
            '1 xícara (chá) de leite:',
            'Frango desfiado temperado com sal e pimenta a gosto',
        ):
            self.assertFalse(is_heading(text), text)
        self.assertFalse(is_part('Ingredientes:'))


if __name__ == '__main__':
    unittest.main()
