import json
import random
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.domain.audit import reconcile, shuffle_result
from receitas.domain.extraction import validate_selection
from receitas.services import http as services
from receitas.services.groq import extract
from receitas.services.http import ServiceError

SRC = 'Ingredientes\n2 ovos\n1 xícara de farinha\n100 g de manteiga\nSirva com arroz'
RECIPE = {'name': 'Bolo', 'video_title': 'Bolo simples', 'description': SRC}


def selection(*pairs, status='encontrada'):
    return {'status': status, 'items': [{'line': n, 'quote': q} for n, q in pairs], 'reason': ''}


FIRST = selection((2, '2 ovos'), (3, '1 xícara de farinha'), (5, 'Sirva com arroz'))
CORRECT = selection((2, '2 ovos'), (3, '1 xícara de farinha'), (4, '100 g de manteiga'))


def response(raw, finish='stop'):
    return {'choices': [{'finish_reason': finish, 'message': {'content': json.dumps(raw)}}]}


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.primary = validate_selection(FIRST, SRC)

    def test_correction_adds_and_removes_with_warning(self):
        result = reconcile(self.primary, CORRECT, SRC)
        self.assertEqual(result['ingredients'], '2 ovos\n1 xícara de farinha\n100 g de manteiga')
        self.assertEqual(result['status'], 'review')
        self.assertEqual([x['line'] for x in result['evidence']], [2, 3, 4])

    def test_reject_entire_audit_if_one_quantity_is_invented(self):
        result = reconcile(self.primary, selection((2, '3 ovos'), (4, '100 g de manteiga')), SRC)
        self.assertEqual(result['ingredients'], self.primary['ingredients'])
        self.assertEqual(result['status'], 'review')

    def test_reject_shortened_quotation(self):
        result = reconcile(self.primary, selection((2, 'ovos'), (3, '1 xícara de farinha')), SRC)
        self.assertEqual(result['ingredients'], self.primary['ingredients'])
        self.assertEqual(result['status'], 'review')

    def test_empty_audit_preserves_initial(self):
        result = reconcile(self.primary, selection(status='ausente'), SRC)
        self.assertEqual(result['ingredients'], self.primary['ingredients'])
        self.assertEqual(result['status'], 'review')

    def test_matching_audit_keeps_status(self):
        self.assertEqual(reconcile(self.primary, FIRST, SRC)['status'], 'grounded')

    def test_primary_review_never_silently_upgraded(self):
        self.assertEqual(reconcile(dict(self.primary, status='review'), FIRST, SRC)['status'], 'review')

    def test_invalid_reference_type(self):
        result = reconcile(self.primary, selection((True, 'Ingredientes')), SRC)
        self.assertEqual(result['ingredients'], self.primary['ingredients'])
        self.assertEqual(result['status'], 'review')

    def test_exact_two_distinct_model_calls_and_source(self):
        with patch('receitas.services.groq.request', side_effect=[response(FIRST), response(CORRECT)]) as req:
            out = extract(RECIPE, DEFAULTS, 'key')
            self.assertEqual(req.call_count, 2)
        a, b = [c.kwargs['json'] for c in req.call_args_list]
        self.assertEqual(a['model'], 'openai/gpt-oss-120b')
        self.assertEqual(
            b['model'], 'openai/gpt-oss-20b'
        )  # written lists: fast and accurate on the free plan
        self.assertFalse(b['include_reasoning'])
        self.assertTrue(b['response_format']['json_schema']['strict'])
        self.assertEqual(json.loads(b['messages'][1]['content'])['linhas']['4'], '100 g de manteiga')
        self.assertEqual(len(json.loads(b['messages'][1]['content'])['selecao_preliminar']), 3)
        self.assertCountEqual(
            out['ingredients'].splitlines(), ['2 ovos', '1 xícara de farinha', '100 g de manteiga']
        )
        self.assertEqual(out['status'], 'review')

    def test_audit_failure_preserves_initial(self):
        with patch('receitas.services.groq.request', side_effect=[response(FIRST), ServiceError('busy')]):
            out = extract(RECIPE, dict(DEFAULTS, shuffle_ingredients=False), 'key')
        self.assertEqual(out['ingredients'], self.primary['ingredients'].lower())
        self.assertEqual(out['status'], 'review')

    def test_truncated_audit_preserves_initial(self):
        with patch(
            'receitas.services.groq.request', side_effect=[response(FIRST), response(CORRECT, 'length')]
        ):
            out = extract(RECIPE, dict(DEFAULTS, shuffle_ingredients=False), 'key')
        self.assertEqual(out['ingredients'], self.primary['ingredients'].lower())
        self.assertEqual(out['status'], 'review')

    def test_shuffle_only_permutation_and_keeps_repetitions(self):
        original = {
            'ingredients': '2 ovos\n1 ovo\n2 ovos\n100 g de farinha',
            'evidence': [{'line': 1}],
            'status': 'review',
        }
        out = shuffle_result(original, random.Random(1))
        self.assertEqual(
            Counter(out['ingredients'].splitlines()), Counter(original['ingredients'].splitlines())
        )
        self.assertNotEqual(out['ingredients'], original['ingredients'])
        self.assertEqual(out['evidence'], original['evidence'])
        self.assertEqual(out['status'], 'review')

    def test_translation_after_audit(self):
        recipe = dict(RECIPE, description='2 eggs\n100 g unsalted butter')
        raw = selection((1, '2 eggs'), (2, '100 g unsalted butter'))
        with patch('receitas.services.groq.request', side_effect=[response(raw), response(raw)]):
            out = extract(recipe, dict(DEFAULTS, shuffle_ingredients=False), 'key')
        self.assertEqual(out['ingredients'], '2 ovos\n100 g de manteiga sem sal')
        self.assertEqual(out['status'], 'review')
        self.assertEqual(out['evidence'][0]['quote'], '2 eggs')

    def test_empty_description_never_calls_api(self):
        with patch('receitas.services.groq.request') as req:
            out = extract(dict(RECIPE, description=''), DEFAULTS, 'key')
            req.assert_not_called()
            self.assertEqual(out['status'], 'review')

    def test_model_rate_limits_are_isolated(self):
        # A wait longer than the app's patience: that model is reported busy, the other one works.
        limited = SimpleNamespace(ok=False, status_code=429, headers={'Retry-After': '3600'})
        success = SimpleNamespace(ok=True, json=lambda: {'ok': True})
        try:
            with (
                patch.object(services.time, 'monotonic', return_value=100.0),
                patch.object(services.random, 'uniform', return_value=0.0),
                patch.object(services.requests, 'request', side_effect=[limited, success]) as req,
            ):
                with self.assertRaises(ServiceError):
                    services.request('POST', 'https://api.groq.com/test', json={'model': 'big'})
                with self.assertRaises(ServiceError):
                    services.request('POST', 'https://api.groq.com/test', json={'model': 'big'})
                self.assertEqual(
                    services.request('POST', 'https://api.groq.com/test', json={'model': 'small'}),
                    {'ok': True},
                )
                self.assertEqual(req.call_count, 2)
        finally:
            services._model_until.clear()
