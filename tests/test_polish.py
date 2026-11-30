import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.domain.extraction import validate_selection
from receitas.domain.language import localize_line, localize_result
from receitas.domain.models import MODELS, effort, request_options
from receitas.services.groq import extract, select


class Polish(unittest.TestCase):
    def test_english_glossary(self):
        self.assertEqual(localize_line('2 eggs'), ('2 ovos', True))
        self.assertEqual(localize_line('1/2 cup of flour'), ('1/2 xícara de farinha', True))
        self.assertEqual(localize_line('100 g butter'), ('100 g de manteiga', True))
        self.assertEqual(localize_line('salt to taste'), ('sal a gosto', True))
        self.assertEqual(localize_line('2 ovos'), ('2 ovos', False))

    def test_localized_warns_and_keeps_evidence(self):
        src = '2 eggs\n1 cup of flour\n2 colheres de sugar'
        raw = {
            'status': 'encontrada',
            'items': [{'line': i, 'quote': q} for i, q in enumerate(src.splitlines(), 1)],
        }
        r = validate_selection(raw, src)
        out = localize_result(r)
        self.assertEqual(out['ingredients'], '2 ovos\n1 xícara de farinha\n2 colheres de sugar')
        self.assertEqual(out['status'], 'review')
        self.assertEqual(out['evidence'], r['evidence'])
        self.assertEqual(r['status'], 'grounded')

    def test_no_guess_for_unknown(self):
        self.assertEqual(
            localize_line('1 cup of chopped fresh herbs'), ('1 cup of chopped fresh herbs', False)
        )
        r = localize_result(
            {'ingredients': '2 ovos\n1 cup of chopped fresh herbs', 'status': 'grounded', 'note': ''}
        )
        self.assertEqual(r['status'], 'review')

    def test_two_readings_actually_concurrent(self):
        barrier = threading.Barrier(2)
        r = {'description': '2 ovos'}
        calls = []

        def fake(recipe, settings, key, second=False):
            calls.append(second)
            barrier.wait(timeout=2)
            return validate_selection(
                {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}]}, '2 ovos'
            )

        with ThreadPoolExecutor(max_workers=2) as pool, patch('receitas.services.groq.select', fake):
            self.assertEqual(
                extract(r, dict(DEFAULTS, _reading_pool=pool, cleanup_pass=False), 'k')['status'], 'grounded'
            )
        self.assertCountEqual(calls, [False, True])

    def test_models_keep_strict_schema(self):
        import json

        recipe = {'name': 'Bolo', 'video_title': 'Bolo', 'description': '2 ovos'}
        data = {
            'choices': [
                {
                    'finish_reason': 'stop',
                    'message': {
                        'content': json.dumps(
                            {'status': 'encontrada', 'items': [{'line': 1, 'quote': '2 ovos'}], 'reason': ''}
                        )
                    },
                }
            ]
        }
        for model in MODELS:
            with patch('receitas.services.groq.request', return_value=data) as req:
                select(recipe, dict(DEFAULTS, model=model), 'k', True)
                body = req.call_args.kwargs['json']
                self.assertTrue(body['response_format']['json_schema']['strict'])
                self.assertEqual(body['model'], model)
                self.assertEqual(
                    body['reasoning_effort'], request_options(model, 'balanced', True)['reasoning_effort']
                )

    def test_profile_effort(self):
        model = 'openai/gpt-oss-120b'
        self.assertEqual([effort(model, 'balanced', b) for b in (False, True)], ['low', 'medium'])
        self.assertEqual(effort(model, 'fast', True), 'low')
        self.assertEqual(effort(model, 'careful', True), 'high')
        self.assertIsNone(effort('unknown', 'fast', False))
