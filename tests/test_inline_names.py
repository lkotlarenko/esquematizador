"""{ingredientes_linha} without measures (3.17): names by a fast model, checked, kept on the recipe,
made by rules when the model can't be reached, and the normal list never touched."""

import json
import unittest
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.documents.template import SAMPLE_RECIPE, render_text, values_for
from receitas.documents.templates import default_template, plain
from receitas.domain.names import (
    check_names,
    fingerprint,
    inline_items,
    inline_line,
    needs_names,
    strip_quantity,
    uses_inline,
    wants_names,
)
from receitas.services import groq
from receitas.services.http import Cancelled, ServiceError

RECIPE = {
    'id': 'abcdefghijk',
    'name': 'Torta de frango',
    'channel': 'Canal',
    'ingredients': 'Massa:\n250g de farinha de trigo\n150ml de leite\n25g de açúcar\nRecheio:\n500 g de frango\n1 copo de requeijão',
    'approved': True,
}
NAMES = ['farinha de trigo', 'leite', 'açúcar', 'frango', 'requeijão']


def reply(names, finish='stop'):
    return {'choices': [{'finish_reason': finish, 'message': {'content': json.dumps({'nomes': names})}}]}


def template(*lines):
    data = default_template()
    data['sections'] = [plain('text', line) for line in lines]
    return data


class Rules(unittest.TestCase):
    def test_measures_come_off(self):
        cases = {
            '250g de farinha de trigo': 'farinha de trigo',
            '150ml de leite': 'leite',
            '3 ovos': 'ovos',
            '2 xícaras (chá) de farinha de trigo': 'farinha de trigo',
            '1colher(sobremesa)de sal': 'sal',
            '3xícaras ou 375g de farinha de trigo': 'farinha de trigo',
            '1 lata (395 g) de leite condensado': 'leite condensado',
            'sal a gosto': 'sal',
            '2 dentes de alho': 'alho',
            '1 e 1/2 xícara de açúcar': 'açúcar',
            '3 a 4 batatas': 'batatas',
            'um fio de azeite': 'azeite',
            'limão': 'limão',
            '1 limão': 'limão',
        }
        for item, name in cases.items():
            self.assertEqual(strip_quantity(item), name, item)

    def test_never_empty(self):
        self.assertEqual(strip_quantity('2 xícaras'), '2 xícaras')


class Answers(unittest.TestCase):
    ITEMS = ['250g de farinha de trigo', '3 ovos', '1 copo de requeijão']

    def test_one_name_per_item_in_order(self):
        self.assertEqual(
            check_names(self.ITEMS, {'nomes': ['Farinha de trigo', 'ovos', 'requeijão.']}),
            ['farinha de trigo', 'ovos', 'requeijão'],
        )

    def test_a_measure_the_model_left_is_taken_off(self):
        items = ['2 dentes de alho', '3 cenouras médias (300 gramas)']
        self.assertEqual(
            check_names(items, {'nomes': ['dentes de alho', 'cenouras médias (300 gramas)']}),
            ['alho', 'cenouras médias'],
        )

    def test_wrong_count_is_not_used(self):
        self.assertIsNone(check_names(self.ITEMS, {'nomes': ['farinha', 'ovos']}))
        self.assertIsNone(check_names(self.ITEMS, {'outra': []}))

    def test_an_invented_or_translated_name_is_made_by_rules(self):
        names = check_names(self.ITEMS, {'nomes': ['wheat flour', 'ovos', 'chocolate']})
        self.assertEqual(names, ['farinha de trigo', 'ovos', 'requeijão'])


class TheLine(unittest.TestCase):
    def test_off_keeps_the_measures(self):
        self.assertEqual(
            inline_line(RECIPE, False),
            'massa: 250g de farinha de trigo, 150ml de leite, 25g de açúcar; recheio: 500 g de frango, 1 copo de requeijão',
        )

    def test_on_uses_saved_names_parts_kept_apart(self):
        recipe = dict(RECIPE, inline_names={'for': fingerprint(RECIPE['ingredients']), 'names': NAMES})
        self.assertEqual(
            inline_line(recipe, True), 'massa: farinha de trigo, leite, açúcar; recheio: frango, requeijão'
        )
        self.assertFalse(needs_names(recipe))

    def test_names_of_an_older_list_are_not_used(self):
        recipe = dict(RECIPE, inline_names={'for': 'outra-lista', 'names': ['x'] * 5})
        self.assertTrue(needs_names(recipe))
        self.assertEqual(  # by rules meanwhile
            inline_line(recipe, True), 'massa: farinha de trigo, leite, açúcar; recheio: frango, requeijão'
        )

    def test_the_normal_list_keeps_every_measure(self):
        text = render_text(
            RECIPE, template('Leva: {ingredientes_linha}', '{ingredientes}'), '2026-05-10', brand=DEFAULTS
        )
        self.assertIn('Leva: massa: farinha de trigo, leite, açúcar; recheio: frango, requeijão', text)
        for line in ('250g de farinha de trigo', '150ml de leite', '500 g de frango', '1 copo de requeijão'):
            self.assertIn(line, text)

    def test_the_option_is_on_by_default_and_can_be_turned_off(self):
        self.assertTrue(DEFAULTS['inline_without_quantities'])
        off = values_for(RECIPE, '2026-05-10', brand=dict(DEFAULTS, inline_without_quantities=False))
        self.assertIn('250g de farinha', off['{ingredientes_linha}'])

    def test_preview_sample_shows_the_real_result(self):
        self.assertEqual(
            values_for(SAMPLE_RECIPE, '2026-05-10')['{ingredientes_linha}'],
            'cenouras, ovos, óleo, açúcar, farinha de trigo, fermento em pó',
        )

    def test_only_templates_that_show_the_line_ask(self):
        self.assertTrue(uses_inline(default_template()))
        self.assertFalse(uses_inline(template('{titulo}', '{ingredientes}')))
        self.assertFalse(
            wants_names(dict(DEFAULTS, template_data=default_template(), inline_without_quantities=False))
        )
        self.assertTrue(wants_names(dict(DEFAULTS, template_data=default_template())))


class Service(unittest.TestCase):
    ITEMS = [item for _, item in inline_items(RECIPE['ingredients'])]

    def test_only_the_ingredient_lines_are_sent_to_the_fast_model(self):
        with patch.object(groq, 'request', return_value=reply(NAMES)) as ask:
            self.assertEqual(groq.ingredient_names(self.ITEMS, 'k'), NAMES)
        body = ask.call_args.kwargs['json']
        self.assertEqual(body['model'], groq.NAMES_MODELS[0])
        self.assertEqual(json.loads(body['messages'][1]['content']), self.ITEMS)
        self.assertNotIn('Torta', json.dumps(body, ensure_ascii=False))  # nothing else about the recipe

    def test_next_model_when_the_first_is_unavailable(self):
        answers = [ServiceError('groq_busy'), reply(NAMES)]

        def ask(*_args, **kwargs):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with patch.object(groq, 'request', side_effect=ask) as calls:
            self.assertEqual(groq.ingredient_names(self.ITEMS, 'k'), NAMES)
        self.assertEqual([c.kwargs['json']['model'] for c in calls.call_args_list], list(groq.NAMES_MODELS))

    def test_saved_once_and_never_asked_again(self):
        recipe = dict(RECIPE)
        with patch.object(groq, 'request', return_value=reply(NAMES)) as ask:
            self.assertTrue(groq.fill_inline_names(recipe, 'k'))
            self.assertFalse(groq.fill_inline_names(recipe, 'k'))  # same list: already there
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(recipe['inline_names']['names'], NAMES)

    def test_unreachable_means_rules_and_nothing_saved(self):
        recipe = dict(RECIPE)
        with patch.object(groq, 'request', side_effect=ServiceError('offline')):
            self.assertFalse(groq.fill_inline_names(recipe, 'k'))
        self.assertNotIn('inline_names', recipe)  # a later document tries again
        self.assertEqual(
            inline_line(recipe, True), 'massa: farinha de trigo, leite, açúcar; recheio: frango, requeijão'
        )

    def test_odd_answers_fall_back(self):
        for bad in (reply(['só um']), reply(NAMES, finish='length'), {'choices': []}):
            recipe = dict(RECIPE)
            with patch.object(groq, 'request', return_value=bad):
                self.assertFalse(groq.fill_inline_names(recipe, 'k'))
            self.assertNotIn('inline_names', recipe)

    def test_pause_is_respected(self):
        with patch.object(groq, 'request', side_effect=Cancelled()), self.assertRaises(Cancelled):
            groq.fill_inline_names(dict(RECIPE), 'k')

    def test_no_key_no_request(self):
        recipe = dict(RECIPE)
        with patch.object(groq, 'request') as ask:
            self.assertFalse(groq.fill_inline_names(recipe, ''))
        ask.assert_not_called()


if __name__ == '__main__':
    unittest.main()
