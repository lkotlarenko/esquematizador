"""Cópia de segurança: what goes in (never the keys, never the big video texts), where (never
loose in her recipes folder), how many, and a restore that adds without replacing anything."""

import errno
import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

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
        write(
            self.home / 'days' / '2026-01-02.json',
            [
                {
                    'id': 'abcdefghijk',
                    'name': 'Bolo',
                    'description': 'descrição longa do vídeo',
                    'transcript': 'tudo o que foi falado',
                    'file': '/docs/Bolo.docx',
                }
            ],
        )
        write(self.home / 'templates' / 'Meu modelo.json', {'name': 'Meu modelo', 'sections': []})
        write(
            self.home / 'variables.json',
            {'version': 1, 'variables': [{'name': 'intro', 'options': ['Oi', 'Olá']}], 'retired': ['velha']},
        )
        write(self.home / 'variaveis-estado.json', {'intro': {'bag': [0], 'size': 2, 'last': 1}})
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
                'variaveis-estado.json',
            },
        )
        for secret in (b'chave-yt-exemplo', b'chave-groq-exemplo', b'AQAAexemplo', b'segredo'):
            self.assertNotIn(secret, everything)
        # Light: the record of each day, not the video texts (her finished recipes live in Drive).
        self.assertNotIn('descrição longa'.encode(), everything)
        self.assertNotIn(b'tudo o que foi falado', everything)
        self.assertIn(b'/docs/Bolo.docx', everything)
        self.assertEqual(list(self.home.glob('.copia-*')), [])  # built here, then moved: nothing left
        self.assertIn(b'Cozinheira Exemplo', everything)
        self.assertFalse(backup.due(self.home, today=date(2026, 3, 5)))
        self.assertTrue(backup.due(self.home, today=date(2026, 3, 8)))

    def test_only_the_newest_four_are_kept(self):
        for day in range(1, 7):
            backup.make_backup(self.home, self.settings, today=date(2026, 3, day))
        kept = sorted(p.name for p in (self.root / 'copias').glob('*.zip'))
        self.assertEqual(kept[0], 'Esquematizador-copia-2026-03-03.zip')
        self.assertEqual(len(kept), 4)
        self.assertEqual(backup.latest(self.settings, self.home).name, 'Esquematizador-copia-2026-03-06.zip')

    def test_where_copies_go(self):
        drive = self.root / 'Drive'
        drive.mkdir()
        self.assertEqual(backup.destination(dict(self.settings), self.home), self.root / 'copias')
        auto = dict(DEFAULTS, drive_mode='sync', sync_path=str(drive), output=str(self.root / 'docs'))
        self.assertEqual(backup.destination(auto, self.home), drive / backup.FOLDER_NAME)
        auto['drive_mode'] = 'off'
        self.assertEqual(backup.destination(auto, self.home), self.home / backup.LOCAL_FOLDER)

    def test_her_drive_recipes_folder_stays_clean(self):
        drive = self.root / 'Drive'
        (drive / '04-12-26').mkdir(parents=True)
        auto = dict(DEFAULTS, drive_mode='sync', sync_path=str(drive), output=str(self.root / 'docs'))
        for day in range(1, 7):
            backup.make_backup(self.home, auto, today=date(2026, 3, day))
        loose = [p.name for p in drive.iterdir() if p.is_file()]
        self.assertEqual(loose, [])  # no .zip, no half-made file next to her recipes
        self.assertEqual(sorted(p.name for p in drive.iterdir()), ['04-12-26', backup.FOLDER_NAME])
        inside = sorted(p.name for p in (drive / backup.FOLDER_NAME).iterdir())
        self.assertEqual(len(inside), 4)
        self.assertTrue(all(n.startswith(backup.PREFIX) and n.endswith('.zip') for n in inside), inside)

    def test_another_drive_gets_a_finished_copy_in_one_step(self):
        real = backup.replace_file
        calls = []

        def cross_device(source, target, sleep=None):
            calls.append(Path(source).name)
            if len(calls) == 1:
                raise OSError(errno.EXDEV, 'outro disco')
            real(source, target)

        with patch.object(backup, 'replace_file', cross_device):
            path = backup.make_backup(self.home, self.settings, today=date(2026, 3, 1))
        self.assertTrue(calls[1].startswith('~$'), calls)  # staged under a name sync tools skip
        self.assertTrue(zipfile.is_zipfile(path))
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), [path.name])
        self.assertEqual(list(self.home.glob('.copia-*')), [])

    def test_leftovers_and_old_copies_next_to_her_documents_are_tidied(self):
        docs = self.root / 'docs'
        old = docs / backup.LEGACY_FOLDER
        write(old / 'x.json', {})
        (old / 'x.json').unlink()
        with zipfile.ZipFile(old / 'Esquematizador-copia-2026-02-01.zip', 'w') as z:
            z.writestr(backup.MANIFEST, '{}')
        (old / 'Esquematizador-copia-2026-02-08.zip.part').write_bytes(b'meio')
        settings = dict(self.settings, output=str(docs))
        (self.root / 'copias').mkdir()
        (self.root / 'copias' / '~$Esquematizador-copia-2026-02-20.tmp').write_bytes(b'meio')
        backup.make_backup(self.home, settings, today=date(2026, 3, 1))
        self.assertFalse(old.exists())  # her documents folder has no copies any more
        self.assertEqual(
            sorted(p.name for p in (self.root / 'copias').iterdir()),
            ['Esquematizador-copia-2026-02-01.zip', 'Esquematizador-copia-2026-03-01.zip'],
        )

    def test_the_old_place_is_still_offered_when_restoring(self):
        docs = self.root / 'docs'
        (docs / backup.LEGACY_FOLDER).mkdir(parents=True)
        (docs / backup.LEGACY_FOLDER / 'Esquematizador-copia-2026-02-01.zip').write_bytes(b'x')
        settings = dict(DEFAULTS, output=str(docs))
        self.assertEqual(backup.latest(settings, self.home).name, 'Esquematizador-copia-2026-02-01.zip')

    def test_a_failure_is_noted_once(self):
        self.assertTrue(backup.note_failure(self.home, date(2026, 3, 1)))
        self.assertFalse(backup.note_failure(self.home, date(2026, 3, 2)))  # never a reminder at every start
        self.assertEqual(backup.status(self.home)['failed'], '2026-03-02')
        backup.make_backup(self.home, self.settings, today=date(2026, 3, 3))
        self.assertNotIn('failed', backup.status(self.home))
        self.assertEqual(backup.status(self.home)['last'], '2026-03-03')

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
        variables = json.loads((new / 'variables.json').read_text(encoding='utf-8'))
        self.assertEqual(variables['retired'], ['velha'])  # a deleted name still prints nothing
        rotation = json.loads((new / 'variaveis-estado.json').read_text(encoding='utf-8'))
        self.assertEqual(rotation['intro']['last'], 1)  # the rotation goes on where it was

    def test_a_damaged_copy_changes_nothing(self):
        copy = backup.make_backup(self.home, self.settings, today=date(2026, 3, 1))
        damaged = self.root / 'meia.zip'
        with zipfile.ZipFile(copy) as z, zipfile.ZipFile(damaged, 'w') as out:
            for info in z.infolist():
                data = z.read(info)
                out.writestr(info, b'{nao e json' if info.filename.startswith('variables') else data)
        new = self.root / 'novo-vazio'
        with self.assertRaises(backup.BackupError) as caught:
            backup.restore_backup(new, damaged, DEFAULTS)
        self.assertEqual(caught.exception.kind, 'backup_damaged')
        self.assertFalse(new.exists() and any(new.rglob('*.json')))

    def test_restore_reads_one_file_at_a_time(self):
        import tracemalloc

        big = self.root / 'grande.zip'
        text = 'farinha ovos leite ' * 3000  # ~57 kB of what was said, per recipe
        with zipfile.ZipFile(big, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr(backup.MANIFEST, json.dumps({'version': 1}))
            for n in range(300):
                z.writestr(
                    f'days/2025-{n // 28 + 1:02d}-{n % 28 + 1:02d}.json',
                    json.dumps([{'id': f'v{n:010d}', 'transcript': text}]),
                )
        tracemalloc.start()
        try:
            added = backup.restore_backup(self.root / 'novo5', big, DEFAULTS)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(added['days'], 300)
        self.assertLess(peak, 4 * 1024 * 1024, peak)  # the whole copy is ~17 MB once opened

    def test_old_full_copies_still_come_back(self):
        old = self.root / 'antiga.zip'
        with zipfile.ZipFile(old, 'w') as z:
            z.writestr(backup.MANIFEST, json.dumps({'version': 1}))
            z.writestr('days/2025-05-05.json', json.dumps([{'id': 'abcdefghijk', 'description': 'longa'}]))
        new = self.root / 'novo4'
        self.assertEqual(backup.restore_backup(new, old, DEFAULTS)['days'], 1)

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
        with self.assertRaises(backup.BackupError) as caught:
            backup.restore_backup(self.root / 'casa', other, {})
        self.assertEqual(caught.exception.kind, 'backup_not_ours')
        broken = self.root / 'quebrado.zip'
        broken.write_bytes(b'PK nada')
        with self.assertRaises(backup.BackupError) as caught:
            backup.restore_backup(self.root / 'casa', broken, {})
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
