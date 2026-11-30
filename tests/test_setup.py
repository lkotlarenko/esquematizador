import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

from receitas.config.defaults import DEFAULTS
from receitas.config.store import KEY_NAMES, ConfigStore
from receitas.config.validation import SetupError, editorial_name, normalized_key, save_configuration
from receitas.services.keys import probe_key
from receitas.system.shortcut import create_desktop_shortcut


class SetupTests(unittest.TestCase):
    def test_name_and_key_validation(self):
        self.assertEqual(editorial_name('  Maria José  '), 'Maria José')
        self.assertEqual(normalized_key('  gsk_abc-1\n'), 'gsk_abc-1')
        self.assertEqual(editorial_name('  '), '')
        for bad in ('A\nB', 'x' * 181):
            with self.assertRaises(SetupError):
                editorial_name(bad)
        for bad in ('a b', 'GROQ_API_KEY=abc', '"abc"', 'x' * 513):
            with self.assertRaises(SetupError):
                normalized_key(bad)

    def response(self, status, data):
        response = Mock(status_code=status)
        response.json.return_value = data
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        return response

    def test_youtube_probe(self):
        with patch(
            'receitas.services.keys.requests.get', return_value=self.response(200, {'items': []})
        ) as call:
            self.assertTrue(probe_key(KEY_NAMES[0], 'abc')[0])
            self.assertNotIn('id', call.call_args.kwargs['params'])
            self.assertFalse(call.call_args.kwargs['allow_redirects'])
            self.assertEqual(call.call_args.kwargs['headers'], {'x-goog-api-key': 'abc'})

    def test_groq_probe_missing_model(self):
        with patch(
            'receitas.services.keys.requests.get', return_value=self.response(200, {'data': [{'id': 'good'}]})
        ):
            self.assertTrue(probe_key(KEY_NAMES[1], 'abc', ['good'])[0])
            self.assertFalse(probe_key(KEY_NAMES[1], 'abc', ['missing'])[0])

    def test_probe_failures_redacted(self):
        for code in (301, 400, 401, 403, 429, 500):
            with patch(
                'receitas.services.keys.requests.get',
                return_value=self.response(code, {'error': 'private-secret'}),
            ):
                ok, msg = probe_key(KEY_NAMES[0], 'private-secret')
                self.assertFalse(ok)
                self.assertNotIn('private-secret', msg)
        with patch('receitas.services.keys.requests.get', side_effect=requests.Timeout('private-secret')):
            ok, msg = probe_key(KEY_NAMES[1], 'private-secret')
            self.assertFalse(ok)
            self.assertNotIn('private-secret', msg)

    def test_malformed_success(self):
        with patch('receitas.services.keys.requests.get', return_value=self.response(200, [])):
            self.assertFalse(probe_key(KEY_NAMES[1], 'abc')[0])

    def test_empty_key_no_request(self):
        with patch('receitas.services.keys.requests.get') as req:
            self.assertFalse(probe_key(KEY_NAMES[0], '')[0])
            req.assert_not_called()

    def test_save_rollback(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, {'YOUTUBE_API_KEY': '', 'GROQ_API_KEY': ''}),
        ):
            root = Path(d)
            store = ConfigStore(root)
            store.save(dict(DEFAULTS), {'GROQ_API_KEY': 'old'})
            before = store.path.read_text()
            app = SimpleNamespace(store=store, settings=dict(DEFAULTS), local_keys={}, keys={})
            with patch('receitas.config.store.atomic_json', side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    save_configuration(app, dict(DEFAULTS, author='New'), dict(GROQ_API_KEY='new'))
            self.assertEqual(store.path.read_text(), before)
            self.assertEqual(app.settings, DEFAULTS)
            save_configuration(app, dict(DEFAULTS, author='Maria'), dict(GROQ_API_KEY='new'))
            self.assertEqual(app.keys['GROQ_API_KEY'], 'new')
            self.assertEqual(app.settings['author'], 'Maria')

    def test_environment_not_persisted(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, {'GROQ_API_KEY': 'external-secret', 'YOUTUBE_API_KEY': ''}),
        ):
            root = Path(d)
            app = SimpleNamespace(
                store=ConfigStore(root), settings=dict(DEFAULTS), local_keys={'GROQ_API_KEY': 'old'}, keys={}
            )
            save_configuration(app, dict(DEFAULTS), {'GROQ_API_KEY': 'external-secret'})
            self.assertNotIn('external-secret', app.store.path.read_text())
            self.assertEqual(app.keys['GROQ_API_KEY'], 'external-secret')

    def test_shortcut_non_windows(self):
        with patch('receitas.system.shortcut.sys.platform', 'linux'):
            with self.assertRaises(SetupError):
                create_desktop_shortcut()
