"""Google Drive "Envio direto": documents stay out of the Drive for desktop folder, and a recipe
made again replaces its own earlier copy instead of becoming "Receita (2)"."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receitas.documents.writer import made_for, save_document
from receitas.services import drive

RECIPE = {
    'id': 'abcdefghijk',
    'name': 'Bolo de fubá',
    'channel': 'Canal',
    'ingredients': '2 ovos',
    'approved': True,
}


class WhereTests(unittest.TestCase):
    def test_direct_mode_never_uses_the_drive_for_desktop_folder(self):
        with tempfile.TemporaryDirectory() as d:
            inside = Path(d) / 'Meu Drive' / 'Receitas'
            with patch.object(drive.Path, 'home', return_value=Path(d) / 'casa'):
                local = drive.documents_root({'output': str(inside), 'drive_mode': 'api'}, roots=[])
                self.assertFalse(drive.inside_drive_folder(local, []))
                self.assertEqual(local.name, 'Receitas')
            # The other modes keep the folder she chose.
            for mode in ('sync', 'off'):
                self.assertEqual(
                    drive.documents_root({'output': str(inside), 'drive_mode': mode}, roots=[]), inside
                )
            plain = Path(d) / 'Documentos' / 'Receitas'
            self.assertEqual(
                drive.documents_root({'output': str(plain), 'drive_mode': 'api'}, roots=[]), plain
            )

    def test_detected_drive_root_counts_too(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / 'G'
            (root / 'Pasta').mkdir(parents=True)
            self.assertTrue(drive.inside_drive_folder(root / 'Pasta', [root]))
            self.assertFalse(drive.inside_drive_folder(Path(d) / 'outra', [root]))


class RegenerateTests(unittest.TestCase):
    def test_own_copy_is_replaced_not_doubled(self):
        with tempfile.TemporaryDirectory() as d:
            backups = Path(d) / 'antes'
            first = Path(save_document(RECIPE, None, '2026-05-10', d, backups=backups))
            self.assertEqual(made_for(first), 'abcdefghijk')
            again = Path(save_document(RECIPE, None, '2026-05-10', d, replace_own=True, backups=backups))
            self.assertEqual(again, first)  # the same name, no "(2)"
            self.assertEqual(len(list(backups.glob('*.docx'))), 1)  # the earlier copy is kept aside
            self.assertEqual(sorted(p.name for p in first.parent.glob('*.docx')), [first.name])

    def test_without_drive_or_for_another_video_nothing_is_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            first = Path(save_document(RECIPE, None, '2026-05-10', d))
            second = Path(save_document(RECIPE, None, '2026-05-10', d))  # Drive off: never overwritten
            self.assertTrue(second.name.endswith('(2).docx'))
            other = dict(RECIPE, id='zzzzzzzzzzz')
            third = Path(save_document(other, None, '2026-05-10', d, replace_own=True))
            self.assertTrue(third.name.endswith('(3).docx'), third.name)  # not hers to replace
            self.assertTrue(first.exists())

    def test_a_file_she_made_herself_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / '10-05-26'
            folder.mkdir()
            (folder / 'Bolo de fubá.docx').write_bytes(b'documento dela')
            made = Path(save_document(RECIPE, None, '2026-05-10', d, replace_own=True))
            self.assertTrue(made.name.endswith('(2).docx'))
            self.assertEqual((folder / 'Bolo de fubá.docx').read_bytes(), b'documento dela')


if __name__ == '__main__':
    unittest.main()
