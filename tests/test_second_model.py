"""Qwen as the second reading: request options, automatic fallback, settings migration."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.config.store import ConfigStore
from receitas.domain.models import DEFAULT_SECOND, request_options
from receitas.services import groq
from receitas.services.http import ServiceError

RECIPE = {
    'name': 'Bolo',
    'video_title': 'Bolo',
    'description': '2 ovos\n1 xícara de farinha',
    'id': 'abcdefghijk',
}


def reply(items, status='encontrada'):
    content = json.dumps({'status': status, 'items': items, 'reason': ''})
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}


GOOD = reply([{'line': 1, 'quote': '2 ovos'}, {'line': 2, 'quote': '1 xícara de farinha'}])


class Options(unittest.TestCase):
    def test_per_family(self):
        self.assertEqual(
            request_options('qwen/qwen3.8-27b', 'balanced', False),
            {'reasoning_effort': 'low', 'reasoning_format': 'hidden'},
        )
        self.assertEqual(request_options('qwen/qwen3.8-27b', 'fast', False)['reasoning_effort'], 'none')
        self.assertEqual(
            request_options('openai/gpt-oss-120b', 'balanced', False),
            {'reasoning_effort': 'low', 'include_reasoning': False},
        )
        self.assertNotIn('reasoning_format', request_options('openai/gpt-oss-20b', 'careful', True))
        self.assertEqual(request_options('alguem/modelo-novo', 'balanced', False), {})

    def test_default_second_model(self):
        self.assertEqual(DEFAULTS['cleanup_model'], DEFAULT_SECOND)
        self.assertFalse(DEFAULTS['cleanup_model_chosen'])


class Fallback(unittest.TestCase):
    def setUp(self):
        groq._UNAVAILABLE.clear()
        self.addCleanup(groq._UNAVAILABLE.clear)

    def test_qwen_gone_uses_gpt_oss_20b_and_remembers(self):
        calls = []

        def fake(method, url, json=None, **_):
            calls.append(json['model'])
            if json['model'] == 'qwen/qwen3.8-27b':
                raise ServiceError('model_unavailable', detail='model_decommissioned')
            self.assertNotIn('reasoning_format', json)  # gpt-oss doesn't accept it
            return GOOD

        with patch('receitas.services.groq.request', side_effect=fake):
            out = groq.extract(dict(RECIPE), dict(DEFAULTS), 'k')
            self.assertEqual(calls, ['openai/gpt-oss-120b', 'qwen/qwen3.8-27b', 'openai/gpt-oss-20b'])
            self.assertEqual(out['status'], 'grounded')
            calls.clear()
            groq.extract(dict(RECIPE), dict(DEFAULTS), 'k')  # the next recipe goes straight to 20b
            self.assertEqual(calls, ['openai/gpt-oss-120b', 'openai/gpt-oss-20b'])

    def test_other_errors_are_not_hidden(self):
        def fake(method, url, json=None, **_):
            if json['model'] == 'qwen/qwen3.8-27b':
                raise ServiceError('busy')
            return GOOD

        with patch('receitas.services.groq.request', side_effect=fake):
            out = groq.extract(dict(RECIPE), dict(DEFAULTS), 'k')
        self.assertIn('audit_failed', out['issues'])
        self.assertEqual(groq._UNAVAILABLE, set())


class Migration(unittest.TestCase):
    def load(self, version, **settings):
        with tempfile.TemporaryDirectory() as d:
            data = {k: v for k, v in DEFAULTS.items() if k not in ('cleanup_model', 'cleanup_model_chosen')}
            data.update(settings)
            path = Path(d) / 'config.json'
            path.write_text(json.dumps({'version': version, 'settings': data, 'keys': {}}), encoding='utf-8')
            loaded = ConfigStore(Path(d)).load([])[0]
            return loaded, json.loads(path.read_text(encoding='utf-8'))['version']

    def test_old_default_moves_to_qwen(self):
        loaded, version = self.load(3, cleanup_model='openai/gpt-oss-20b')
        self.assertEqual(loaded['cleanup_model'], DEFAULT_SECOND)
        self.assertEqual(version, 4)

    def test_other_choices_are_kept(self):
        for model in ('openai/gpt-oss-120b', 'empresa/modelo-proprio'):
            with self.subTest(model=model):
                self.assertEqual(self.load(3, cleanup_model=model)[0]['cleanup_model'], model)

    def test_deliberate_choice_after_3_4_is_kept(self):
        loaded, _ = self.load(4, cleanup_model='openai/gpt-oss-20b', cleanup_model_chosen=True)
        self.assertEqual(loaded['cleanup_model'], 'openai/gpt-oss-20b')
        loaded, _ = self.load(4, cleanup_model='openai/gpt-oss-20b')
        self.assertEqual(loaded['cleanup_model'], 'openai/gpt-oss-20b')  # v4 files are never migrated again


if __name__ == '__main__':
    unittest.main()
