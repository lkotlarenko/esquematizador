"""3.12 small comforts: the time estimate, the window coming back as she left it, printing and
the taskbar blink (the parts that don't need a window)."""

import sys
import unittest
from unittest.mock import patch

from receitas.domain.eta import estimate
from receitas.system import desktop
from receitas.ui.window_size import clamp


class EstimateTests(unittest.TestCase):
    def test_says_it_calmly(self):
        self.assertEqual(estimate(60, 2, 4), 'falta mais ou menos um minuto')
        self.assertEqual(estimate(60, 2, 6), 'faltam uns 2 minutos')
        self.assertEqual(estimate(10, 5, 6), 'falta menos de um minuto')
        self.assertEqual(estimate(600, 1, 20), 'falta mais de uma hora')

    def test_too_early_or_done(self):
        self.assertEqual(estimate(5, 1, 10), '')  # one quick recipe says nothing yet
        self.assertEqual(estimate(30, 0, 10), '')
        self.assertEqual(estimate(30, 10, 10), '')


class WindowSizeTests(unittest.TestCase):
    def test_fits_a_smaller_screen(self):
        self.assertEqual(clamp('1600x1000+900+500', 1366, 768, 760, 560), '1366x728+0+0')
        self.assertEqual(clamp('1000x700+100+50', 1920, 1080, 760, 560), '1000x700+100+50')

    def test_never_off_the_screen(self):
        self.assertEqual(clamp('900x600+-400+-200', 1920, 1080, 760, 560), '900x600+0+0')
        self.assertEqual(clamp('900x600+3000+2000', 1920, 1080, 760, 560), '900x600+1020+440')

    def test_never_below_the_minimum(self):
        self.assertEqual(clamp('300x200+10+10', 1920, 1080, 760, 560), '760x560+10+10')

    def test_rubbish_is_ignored(self):
        for text in ('', 'zoomed', 'grande', '10x10'):
            self.assertIsNone(clamp(text, 1920, 1080, 760, 560))


class DesktopTests(unittest.TestCase):
    @unittest.skipIf(sys.platform == 'win32', 'elsewhere only')
    def test_printing_and_blinking_say_when_not_available(self):
        self.assertFalse(desktop.print_file('/dados/Receita.docx'))
        self.assertFalse(desktop.flash_taskbar(1234))

    def test_windows_print_uses_the_print_verb(self):
        with (
            patch.object(desktop.sys, 'platform', 'win32'),
            patch.object(desktop.os, 'startfile', create=True) as startfile,
        ):
            self.assertTrue(desktop.print_file('C:/Receitas/Bolo.docx'))
        startfile.assert_called_once_with('C:/Receitas/Bolo.docx', 'print')

    def test_no_window_no_blink(self):
        self.assertFalse(desktop.flash_taskbar(0))


if __name__ == '__main__':
    unittest.main()
