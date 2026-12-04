import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.config.store import CONFIG_VERSION, ConfigStore, app_home, clean_config, read_env_file
from receitas.documents.templates import BUILTIN_NAME, LEGACY_TEMPLATE

ROOT = Path(__file__).resolve().parent.parent


class ConfigTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.store = ConfigStore(self.home)

    def test_first_run_uses_generic_defaults_and_writes_nothing(self):
        settings, keys, migrated = self.store.load([])
        self.assertFalse(migrated)
        self.assertFalse(self.store.path.exists())
        import tests

        self.assertEqual(tests.SHIPPED_AUTHOR, '')  # no name is ever built into the app
        self.assertEqual(settings['author'], DEFAULTS['author'])
        self.assertEqual(settings['social_handle'], '')
        self.assertEqual(settings['social_url'], '')
        self.assertEqual(keys, {'YOUTUBE_API_KEY': '', 'GROQ_API_KEY': ''})

    def test_round_trip(self):
        self.store.save(dict(DEFAULTS, author='Pessoa Exemplo'), {'GROQ_API_KEY': ' gsk_test '})
        data = json.loads(self.store.path.read_text())
        self.assertEqual(data['version'], CONFIG_VERSION)
        if 'protected_keys' in data:  # Windows: encrypted for this user, never in plain text
            self.assertEqual(data['keys']['GROQ_API_KEY'], '')
            self.assertNotIn('gsk_test', self.store.path.read_text())
        else:
            self.assertEqual(data['keys']['GROQ_API_KEY'], 'gsk_test')
        settings, keys, migrated = ConfigStore(self.home).load([])
        self.assertEqual(settings['author'], 'Pessoa Exemplo')
        self.assertEqual(keys['GROQ_API_KEY'], 'gsk_test')
        self.assertFalse(migrated)
        if os.name != 'nt':
            self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)

    def test_legacy_files_migrate_once(self):
        legacy_template = LEGACY_TEMPLATE.replace('$Author$', 'Pessoa Antiga').replace(
            '$SocialText$',
            'Gostou? Siga o @perfil_antigo no Instagram. Lá tem receitinhas como essa todos os dias.',
        )
        (self.home / 'settings.json').write_text(
            json.dumps({'template': legacy_template, 'workers': 2}), encoding='utf-8'
        )
        (self.home / 'keys.env').write_text(
            'YOUTUBE_API_KEY=yt-test\nGROQ_API_KEY="gsk-test"\n', encoding='utf-8'
        )
        with patch('receitas.config.store.legacy_env_files', return_value=[self.home / 'keys.env']):
            settings, keys, migrated = self.store.load([])
        self.assertTrue(migrated)
        self.assertTrue(self.store.path.exists())
        self.assertEqual(settings['author'], 'Pessoa Antiga')
        self.assertEqual(settings['social_handle'], '@perfil_antigo')
        self.assertEqual(settings['workers'], 2)
        self.assertEqual(settings['active_template'], BUILTIN_NAME)  # the names moved to settings
        self.assertFalse((self.home / 'templates').exists())
        self.assertIn('no Instagram', settings['social_text'])
        self.assertEqual(keys, {'YOUTUBE_API_KEY': 'yt-test', 'GROQ_API_KEY': 'gsk-test'})
        self.assertFalse((self.home / 'settings.json').exists())
        self.assertFalse((self.home / 'keys.env').exists())
        self.assertEqual(len(list(self.home.glob('*.migrado-*'))), 2)
        self.assertFalse(ConfigStore(self.home).load([])[2])

    def test_corrupt_config_is_quarantined(self):
        self.store.path.write_text('{broken')
        notices = []
        settings, keys, _ = self.store.load(notices)
        self.assertEqual(settings, DEFAULTS)
        self.assertTrue(notices)
        self.assertTrue(list(self.home.glob('config.json.danificado-*')))

    def test_rejects_future_version_and_bad_keys(self):
        for bad in ({'version': CONFIG_VERSION + 1}, {'keys': {'GROQ_API_KEY': 5}}, {'settings': []}, []):
            with self.assertRaises(ValueError):
                clean_config(bad)

    def test_env_reader(self):
        p = self.home / '.env'
        p.write_text('# comment\nexport GROQ_API_KEY=abc\nOTHER=x\nYOUTUBE_API_KEY=\n')
        self.assertEqual(read_env_file(p), {'GROQ_API_KEY': 'abc', 'YOUTUBE_API_KEY': ''})
        self.assertEqual(read_env_file(self.home / 'missing'), {})

    def test_home_override(self):
        with patch.dict(os.environ, {'ESQUEMATIZADOR_HOME': str(self.home)}):
            self.assertEqual(app_home(), self.home)

    def test_example_config_is_valid_and_generic(self):
        data = json.loads((ROOT / 'config.example.json').read_text(encoding='utf-8'))
        settings, keys = clean_config(data)
        self.assertEqual(keys, {'YOUTUBE_API_KEY': '', 'GROQ_API_KEY': ''})
        self.assertTrue(settings['social_url'].startswith('https://exemplo.com/'))
