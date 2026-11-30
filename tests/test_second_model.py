"""Second reading: GPT-OSS 20B for written lists, Qwen (thinking off) for speech, fallback, migrations."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.config.store import CONFIG_VERSION, ConfigStore
from receitas.domain.models import DEFAULT_SECOND, SPEECH_SECOND, request_options
from receitas.domain.spoken import validate_spoken
from receitas.services import groq
from receitas.services.http import ServiceError

RECIPE = {
    'name': 'Bolo',
    'video_title': 'Bolo',
    'description': '2 ovos\n1 xícara de farinha',
    'id': 'abcdefghijk',
}


def reply(content):
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(content)}}]}


GOOD = reply(
    {
        'status': 'encontrada',
        'items': [{'line': 1, 'quote': '2 ovos'}, {'line': 2, 'quote': '1 xícara de farinha'}],
        'reason': '',
    }
)
SOURCES = {'fala': {1: 'aí coloca dois ovos'}}
SPOKEN = reply(
    {
        'status': 'revisar',
        'items': [{'fonte': 'fala', 'line': 1, 'quote': 'dois ovos', 'texto': '2 ovos'}],
        'reason': '',
    }
)


class Routing(unittest.TestCase):
    def setUp(self):
        groq._UNAVAILABLE.clear()
        self.addCleanup(groq._UNAVAILABLE.clear)

    def test_defaults(self):
        self.assertEqual(DEFAULTS['cleanup_model'], 'openai/gpt-oss-20b')
        self.assertEqual(SPEECH_SECOND, 'qwen/qwen3.8-27b')
        self.assertEqual(
            request_options('qwen/qwen3.8-27b', 'balanced', False),
            {'reasoning_effort': 'none', 'reasoning_format': 'hidden'},
        )
        self.assertEqual(
            request_options('openai/gpt-oss-20b', 'balanced', False),
            {'reasoning_effort': 'low', 'include_reasoning': False},
        )
        self.assertEqual(request_options('alguem/modelo-novo', 'balanced', False), {})

    def test_written_list_checked_by_20b(self):
        with patch('receitas.services.groq.request', side_effect=[GOOD, GOOD]) as req:
            groq.extract(dict(RECIPE), dict(DEFAULTS), 'k')
        self.assertEqual(
            [c.kwargs['json']['model'] for c in req.call_args_list], ['openai/gpt-oss-120b', DEFAULT_SECOND]
        )

    def test_speech_checked_by_qwen_with_thinking_off(self):
        first = validate_spoken(json.loads(SPOKEN['choices'][0]['message']['content']), SOURCES)
        with patch('receitas.services.groq.request', return_value=SPOKEN) as req:
            groq.spoken_audit(dict(RECIPE), SOURCES, first, dict(DEFAULTS), 'k')
        body = req.call_args.kwargs['json']
        self.assertEqual(body['model'], 'qwen/qwen3.8-27b')
        self.assertEqual(body['reasoning_effort'], 'none')
        self.assertEqual(body['reasoning_format'], 'hidden')

    def test_qwen_gone_speech_falls_back_to_20b_and_remembers(self):
        first = validate_spoken(json.loads(SPOKEN['choices'][0]['message']['content']), SOURCES)
        calls = []

        def fake(method, url, json=None, **_):
            calls.append(json['model'])
            if json['model'] == 'qwen/qwen3.8-27b':
                raise ServiceError('model_unavailable', detail='model_decommissioned')
            self.assertNotIn('reasoning_format', json)
            return SPOKEN

        with patch('receitas.services.groq.request', side_effect=fake):
            groq.spoken_audit(dict(RECIPE), SOURCES, first, dict(DEFAULTS), 'k')
            groq.spoken_audit(dict(RECIPE), SOURCES, first, dict(DEFAULTS), 'k')
        self.assertEqual(calls, ['qwen/qwen3.8-27b', 'openai/gpt-oss-20b', 'openai/gpt-oss-20b'])

    def test_other_errors_are_not_hidden(self):
        def fake(method, url, json=None, **_):
            if json['model'] == DEFAULT_SECOND:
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

    def test_3x_default_stays_20b(self):
        loaded, version = self.load(3, cleanup_model='openai/gpt-oss-20b')
        self.assertEqual((loaded['cleanup_model'], version), ('openai/gpt-oss-20b', CONFIG_VERSION))

    def test_3_4_qwen_default_goes_back_to_20b(self):
        self.assertEqual(
            self.load(4, cleanup_model='qwen/qwen3.8-27b')[0]['cleanup_model'], 'openai/gpt-oss-20b'
        )

    def test_choices_are_kept(self):
        loaded, _ = self.load(4, cleanup_model='qwen/qwen3.8-27b', cleanup_model_chosen=True)
        self.assertEqual(loaded['cleanup_model'], 'qwen/qwen3.8-27b')
        for model in ('openai/gpt-oss-120b', 'empresa/modelo-proprio'):
            with self.subTest(model=model):
                self.assertEqual(self.load(4, cleanup_model=model)[0]['cleanup_model'], model)
        self.assertEqual(
            self.load(5, cleanup_model='qwen/qwen3.8-27b')[0]['cleanup_model'], 'qwen/qwen3.8-27b'
        )


if __name__ == '__main__':
    unittest.main()
