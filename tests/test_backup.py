"""Cópia de segurança: what goes in (never the keys), where, how many, and a restore that adds
without ever replacing what is already on the computer."""

import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from receitas.config.defaults import DEFAULTS
from receitas.storage import backup


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8')


class BackupTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.home = self.root / 'casa'
        write(
            self.home / 'config.json',
            {
                'version': 5,
                'settings': dict(DEFAULTS, author='Cozinheira Exemplo', oauth_file='/dados/segredo.json'),
                'keys': {'YOUTUBE_API_KEY': 'chave-yt-exemplo', 'GROQ_API_KEY': 'chave-groq-exemplo'},
                'protected_keys': 'AQAAexemplo',
            },
        )
        write(self.home / 'days' / '2026-01-02.json', [{'id': 'abcdefghijk', 'name': 'Bolo'}])
        write(self.home / 'templates' / 'Meu modelo.json', {'name': 'Meu modelo', 'sections': []})
        write(
            self.home / 'variables.json', {'version': 1, 'variables': [{'name': 'intro', 'options': ['Oi']}]}
        )
        write(self.home / 'drive-token.json', {'token': 'segredo'})
        self.settings = dict(DEFAULTS, backup_folder=str(self.root / 'copias'))

    def test_copy_has_her_things_and_never_the_keys(self):
        path = backup.make_backup(self.home, self.settings, today=date(2026, 3, 1))
        self.assertEqual(path.name, 'Esquematizador-copia-2026-03-01.zip')
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            everything = b''.join(z.read(n) for n in names)
        self.assertEqual(
            names,
            {
                backup.MANIFEST,
                'config.json',
                'days/2026-01-02.json',
                'templates/Meu modelo.json',
                'variables.json',
            },
        )
        for secret in (b'chave-yt-exemplo', b'chave-groq-exemplo', b'AQAAexemplo', b'segredo'):
            self.assertNotIn(secret, everything)
        self.assertIn(b'Cozinheira Exemplo', everything)
        self.assertFalse(backup.due(self.home, today=date(2026, 3, 5)))
        self.assertTrue(backup.due(self.home, today=date(2026, 3, 8)))

    def test_only_the_newest_four_are_kept(self):
        for day in range(1, 7):
            backup.make_backup(self.home, self.settings, today=date(2026, 3, day))
        kept = sorted(p.name for p in (self.root / 'copias').glob('*.zip'))
        self.assertEqual(kept[0], 'Esquematizador-copia-2026-03-03.zip')
        self.assertEqual(len(kept), 4)
        self.assertEqual(backup.latest(self.settings).name, 'Esquematizador-copia-2026-03-06.zip')

    def test_where_copies_go(self):
        drive = self.root / 'Drive'
        drive.mkdir()
        self.assertEqual(backup.destination(dict(self.settings)), self.root / 'copias')
        auto = dict(DEFAULTS, drive_mode='sync', sync_path=str(drive), output=str(self.root / 'docs'))
        self.assertEqual(backup.destination(auto), drive / backup.FOLDER_NAME)
        auto['drive_mode'] = 'off'
        self.assertEqual(backup.destination(auto), self.root / 'docs' / backup.FOLDER_NAME)

    def test_restore_on_a_new_computer_and_without_replacing(self):
        copy = backup.make_backup(self.home, self.settings, today=date(2026, 3, 1))
        new = self.root / 'novo'
        write(new / 'days' / '2026-01-02.json', [{'id': 'zzzzzzzzzzz', 'name': 'Já estava aqui'}])
        write(new / 'templates' / 'Meu modelo.json', {'name': 'Meu modelo', 'sections': ['meu']})
        write(new / 'config.json', {'version': 5, 'settings': {'theme': 'dark'}, 'keys': {}})
        added = backup.restore_backup(new, copy, DEFAULTS)
        day = json.loads((new / 'days' / '2026-01-02.json').read_text(encoding='utf-8'))
        self.assertEqual([r['id'] for r in day], ['zzzzzzzzzzz', 'abcdefghijk'])  # merged, nothing lost
        self.assertEqual(
            json.loads((new / 'templates' / 'Meu modelo.json').read_text(encoding='utf-8'))['sections'],
            ['meu'],
        )
        settings = json.loads((new / 'config.json').read_text(encoding='utf-8'))['settings']
        self.assertEqual(settings['author'], 'Cozinheira Exemplo')
        self.assertEqual(settings['theme'], 'dark')  # her choice on this computer stays
        self.assertNotIn('oauth_file', settings)
        self.assertEqual(added['recipes'], 1)
        self.assertEqual(added['variables'], 1)
        self.assertEqual(backup.restore_backup(new, copy, DEFAULTS)['recipes'], 0)  # twice: nothing new

    def test_another_computers_folders_are_not_taken(self):
        settings = dict(DEFAULTS, output='/pasta/que/nao/existe', author='Cozinheira Exemplo')
        write(self.home / 'config.json', {'version': 5, 'settings': settings, 'keys': {}})
        copy = backup.make_backup(self.home, self.settings)
        new = self.root / 'novo2'
        backup.restore_backup(new, copy, DEFAULTS)
        restored = json.loads((new / 'config.json').read_text(encoding='utf-8'))['settings']
        self.assertNotIn('output', restored)
        self.assertEqual(restored['author'], 'Cozinheira Exemplo')

    def test_other_files_are_refused_calmly(self):
        other = self.root / 'outro.zip'
        with zipfile.ZipFile(other, 'w') as z:
            z.writestr('foto.jpg', b'x')
        with self.assertRaises(backup.BackupError):
            backup.read_backup(other)
        broken = self.root / 'quebrado.zip'
        broken.write_bytes(b'PK nada')
        with self.assertRaises(backup.BackupError) as caught:
            backup.read_backup(broken)
        self.assertIn('cópia', str(caught.exception))

    def test_names_outside_the_data_folder_are_ignored(self):
        evil = self.root / 'copia.zip'
        with zipfile.ZipFile(evil, 'w') as z:
            z.writestr(backup.MANIFEST, '{}')
            z.writestr('../fora.json', '[]')
            z.writestr('days/../../fora.json', '[]')
            z.writestr('days/2026-01-09.json', '[{"id": "abcdefghijk"}]')
        new = self.root / 'novo3'
        backup.restore_backup(new, evil, DEFAULTS)
        self.assertFalse((self.root / 'fora.json').exists())
        self.assertTrue((new / 'days' / '2026-01-09.json').exists())


if __name__ == '__main__':
    unittest.main()
