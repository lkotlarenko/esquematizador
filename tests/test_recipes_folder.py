"""'Abrir pasta das receitas': Google Drive on the web when Drive is used, this computer otherwise."""

import tempfile
import unittest
from pathlib import Path

from receitas.services import drive

ISO = '2026-12-01'


class Location(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.settings = {'output': str(self.home / 'docs'), 'drive_mode': 'off', 'sync_path': ''}

    def test_only_on_this_computer(self):
        web, local = drive.recipes_location(self.settings, self.home, ISO)
        self.assertIsNone(web)
        self.assertEqual(local, self.home / 'docs' / '01-12-26')

    def test_direct_upload_opens_the_day_folder_on_drive(self):
        self.settings['drive_mode'] = 'api'
        self.assertEqual(drive.recipes_location(self.settings, self.home, ISO)[0], None)  # nothing sent yet
        drive.remember_folders(self.home, 'RootFolderId123', ISO, 'DayFolderId4567')
        web, _ = drive.recipes_location(self.settings, self.home, ISO)
        self.assertEqual(web, 'https://drive.google.com/drive/folders/DayFolderId4567')
        # Another day without uploads: the main "Receitas" folder.
        web, _ = drive.recipes_location(self.settings, self.home, '2026-12-02')
        self.assertEqual(web, 'https://drive.google.com/drive/folders/RootFolderId123')

    def test_damaged_folder_file_falls_back_to_this_computer(self):
        self.settings['drive_mode'] = 'api'
        (self.home / drive.FOLDERS_FILE).write_text('{"root": "x y"}', encoding='utf-8')
        self.assertIsNone(drive.recipes_location(self.settings, self.home, ISO)[0])
        (self.home / drive.FOLDERS_FILE).write_text('not json', encoding='utf-8')
        self.assertIsNone(drive.recipes_location(self.settings, self.home, ISO)[0])

    def test_drive_for_desktop_searches_the_folder_on_the_web_and_keeps_the_synced_one(self):
        synced = self.home / 'Meu Drive' / 'Receitas'
        (synced / '01-12-26').mkdir(parents=True)
        self.settings.update(drive_mode='sync', sync_path=str(synced))
        web, local = drive.recipes_location(self.settings, self.home, ISO)
        self.assertEqual(web, 'https://drive.google.com/drive/search?q=title%3A%22Receitas%22')
        self.assertEqual(local, synced / '01-12-26')
        web, local = drive.recipes_location(self.settings, self.home, '2026-12-03')
        self.assertEqual(local, synced)  # no folder for that day yet

    def test_only_ids_are_kept(self):
        drive.remember_folders(self.home, 'RootFolderId123', ISO, 'DayFolderId4567')
        text = (self.home / drive.FOLDERS_FILE).read_text(encoding='utf-8')
        self.assertIn('RootFolderId123', text)
        self.assertNotIn('@', text)


if __name__ == '__main__':
    unittest.main()
