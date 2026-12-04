import random
import unittest
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.documents.template import render_text
from receitas.documents.templates import default_template
from receitas.domain.audit import finish_list, lowercase_result, shuffle_result
from receitas.domain.extraction import validate_selection
from receitas.services.groq import extract
from receitas.services.http import ServiceError
from tests.test_audit import RECIPE, response, selection


class FinalFormatTests(unittest.TestCase):
    def test_lowercase_preserves_quantity_accents_and_evidence(self):
        source = '½ XÍCARA DE AÇÚCAR\n250 ML DE LEITE\n2 OVOS OU 1 BANANA\n1 PITADA DE SAL'
        raw = selection(*enumerate(source.splitlines(), 1))
        result = validate_selection(raw, source)
        final = lowercase_result(result)
        self.assertEqual(final['ingredients'], source.lower())
        self.assertEqual(final['evidence'], result['evidence'])
        self.assertEqual(final['status'], 'grounded')

    def test_case_and_shuffle_after_two_model_passes(self):
        source = '2 OVOS\n100 G DE FARINHA\n2 OVOS\n1/2 XÍCARA DE AÇÚCAR'
        raw = selection(*enumerate(source.splitlines(), 1))
        recipe = dict(RECIPE, description=source)
        with patch('receitas.services.groq.request', side_effect=[response(raw), response(raw)]):
            out = extract(recipe, DEFAULTS, 'key')
        # The models' answer keeps the source order; the program mixes it afterwards, once.
        self.assertEqual(out['ingredients'], source.lower())
        final = finish_list(out, DEFAULTS, source)
        self.assertCountEqual(final['ingredients'].splitlines(), source.lower().splitlines())
        self.assertNotEqual(final['ingredients'], source.lower())
        self.assertEqual(final['evidence'][0]['quote'], '2 OVOS')
        self.assertEqual(finish_list(out, dict(DEFAULTS, shuffle_ingredients=False), source), out)

    def test_audit_failure_still_formats(self):
        source = '2 OVOS\n1 LIMÃO'
        raw = selection(*enumerate(source.splitlines(), 1))
        with patch('receitas.services.groq.request', side_effect=[response(raw), ServiceError('busy')]):
            out = extract(dict(RECIPE, description=source), DEFAULTS, 'key')
        self.assertEqual(out['ingredients'], '2 ovos\n1 limão')
        self.assertEqual(finish_list(out, DEFAULTS, source)['ingredients'], '1 limão\n2 ovos')
        self.assertEqual(out['status'], 'review')

    def test_english_cleanup_before_lowercase(self):
        source = '2 EGGS\n1 CUP OF FLOUR'
        raw = selection(*enumerate(source.splitlines(), 1))
        with patch('receitas.services.groq.request', side_effect=[response(raw), response(raw)]):
            out = extract(dict(RECIPE, description=source), DEFAULTS, 'key')
        self.assertCountEqual(out['ingredients'].splitlines(), ['2 ovos', '1 xícara de farinha'])
        self.assertEqual(out['status'], 'review')

    def test_component_boundaries(self):
        source = 'MASSA:\n2 OVOS\n1 XÍCARA DE FARINHA\nRECHEIO:\n200 G DE QUEIJO\n1 TOMATE'
        raw = selection(*[(n, q) for n, q in enumerate(source.splitlines(), 1) if n not in (1, 4)])
        result = lowercase_result(validate_selection(raw, source))
        final = shuffle_result(result, random.Random(4), source)
        # 3.16: the part headings stay above their own ingredients; each part is mixed on its own.
        self.assertEqual(
            final['ingredients'], 'massa:\n1 xícara de farinha\n2 ovos\nrecheio:\n1 tomate\n200 g de queijo'
        )
        self.assertEqual(final['status'], 'review')

    def test_literal_heading_stays_fixed(self):
        original = {
            'ingredients': 'massa:\n2 ovos\n1 xícara de farinha\nrecheio:\n200 g de queijo\n1 tomate',
            'evidence': [],
            'status': 'grounded',
        }
        final = shuffle_result(original, random.Random(0))
        self.assertEqual(
            final['ingredients'], 'massa:\n1 xícara de farinha\n2 ovos\nrecheio:\n1 tomate\n200 g de queijo'
        )

    def test_single_and_duplicate_only(self):
        for text in ('', '2 ovos', '2 ovos\n2 ovos'):
            original = {'ingredients': text, 'evidence': [], 'status': 'grounded'}
            self.assertEqual(shuffle_result(original)['ingredients'], text)

    def test_export_lowercases_only_ingredients_and_keeps_warning(self):
        recipe = {
            'name': 'Bolo',
            'id': 'abcdefghijk',
            'channel': 'Canal ABC',
            'ingredients': '2 OVOS\n½ XÍCARA DE AÇÚCAR',
        }
        out = render_text(recipe, default_template(), '2026-11-25', True)
        self.assertIn('CONFERIR LISTA:\n2 ovos\n½ xícara de açúcar', out)
        self.assertIn('Canal ABC', out)
        self.assertIn('Modo de preparo', out)
