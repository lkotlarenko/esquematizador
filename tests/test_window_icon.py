"""The app icon file for Windows titlebars and the taskbar: found in every install layout, all sizes."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from receitas.system import desktop


class IconFile(unittest.TestCase):
    def test_found_from_the_source_files_with_every_size(self):
        ico = desktop.icon_file()
        self.assertIsNotNone(ico)
        sizes = Image.open(ico).info['sizes']
        for side in (16, 24, 32, 48, 256):
            self.assertIn((side, side), sizes)

    def test_found_in_the_installed_app_layouts(self):
        shipped = desktop.icon_file()
        with tempfile.TemporaryDirectory() as tmp:
            d = str(Path(tmp).resolve())  # macOS /private and Windows short names
            # PyInstaller --onedir: <app>/_internal/receitas/Receitas.ico, the program in <app>.
            internal = Path(d) / '_internal' / 'receitas'
            internal.mkdir(parents=True)
            (internal / desktop.ICON_NAME).write_bytes(shipped.read_bytes())
            with patch.object(desktop, '__file__', str(Path(d) / 'nowhere' / 'system' / 'desktop.py')):
                self.assertEqual(
                    desktop.icon_file(frozen_root=str(Path(d) / '_internal')), internal / desktop.ICON_NAME
                )
                self.assertEqual(
                    desktop.icon_file(frozen_root='', executable=str(Path(d) / 'Esquematizador.exe')),
                    internal / desktop.ICON_NAME,
                )
                self.assertIsNone(desktop.icon_file(frozen_root='', executable=str(Path(d) / 'x' / 'a.exe')))

    @unittest.skipIf(sys.platform == 'win32', 'not Windows')
    def test_windows_only_call_is_harmless_elsewhere(self):
        self.assertFalse(desktop.set_windows_icon(123, desktop.icon_file()))


if __name__ == '__main__':
    unittest.main()
