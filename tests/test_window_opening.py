"""How windows open (3.19): the pieces that don't need a screen. See gui_window_opening for the rest."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

from receitas.system import compositor, fonts
from receitas.ui import present, steady

UI = Path(__file__).resolve().parent.parent / 'receitas' / 'ui'


class FakeDwm:
    def __init__(self, result=0):
        self.calls, self.result = [], result

    def DwmSetWindowAttribute(self, handle, attribute, value, size):  # noqa: N802 (Windows name)
        self.calls.append((handle.value, attribute, value._obj.value, size))
        return self.result


class FakeWidget:
    """Just enough of a Tk widget for ``on_width``."""

    def __init__(self, path):
        self.path, self.jobs, self.handler = path, {}, None

    def __str__(self):
        return self.path

    def bind(self, _sequence, handler, add=None):
        self.handler = handler

    def after_idle(self, job):
        name = f'job{len(self.jobs)}'
        self.jobs[name] = job
        return name

    def after_cancel(self, name):
        self.jobs.pop(name, None)

    def resize(self, width):
        self.handler(SimpleNamespace(widget=self, width=width))


class Cloak(unittest.TestCase):
    def test_hides_and_shows_without_animation(self):
        dwm = FakeDwm()
        self.assertTrue(compositor.cloak(77, dwm))
        self.assertEqual([c[:3] for c in dwm.calls], [(77, compositor.CLOAK, 1), (77, 3, 1)])
        dwm.calls.clear()
        self.assertTrue(compositor.uncloak(77, dwm))
        self.assertEqual([c[:3] for c in dwm.calls], [(77, compositor.CLOAK, 0), (77, 3, 0)])

    def test_a_refusal_or_no_window_is_said_so(self):
        self.assertFalse(compositor.cloak(77, FakeDwm(result=-1)))
        self.assertFalse(compositor.cloak(0, FakeDwm()))


class Wrapping(unittest.TestCase):
    def test_first_width_at_once_then_once_per_burst(self):
        seen, widget = [], FakeWidget('.a.page')
        steady.on_width(widget, seen.append)
        widget.resize(500)
        self.assertEqual(seen, [500])  # never painted once at the wrong width
        for width in (510, 520, 530):
            widget.resize(width)
        self.assertEqual((seen, len(widget.jobs)), ([500], 1))

    def test_a_window_about_to_appear_wraps_everything_now(self):
        seen, other = [], []
        inside, outside = FakeWidget('.win.page'), FakeWidget('.window2.page')
        steady.on_width(inside, seen.append)
        steady.on_width(outside, other.append)
        for widget in (inside, outside):
            widget.resize(400)
            widget.resize(640)
        self.assertEqual(steady.flush('.win'), 1)
        self.assertEqual((seen, other), ([400, 640], [400]))
        self.assertEqual((steady.waiting('.win'), inside.jobs), ([], {}))
        self.assertEqual(steady.flush('.win'), 0)
        self.assertEqual(steady.flush('.window2'), 1)


class EveryWindow(unittest.TestCase):
    """Every window of the program goes through ``ui/present`` (or ``feedback``, which does)."""

    def test_no_window_shows_itself(self):
        for path in UI.rglob('*.py'):
            if path.name == 'present.py':
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                shows = node.func.attr in ('deiconify', 'wait_visibility')
                self.assertFalse(shows, f'{path.name}:{node.lineno} shows a window itself')

    def test_windows_go_out_of_sight_as_soon_as_they_exist(self):
        for path in UI.rglob('*.py'):
            lines = path.read_text(encoding='utf-8').splitlines()
            for number, line in enumerate(lines):
                if 'tk.Toplevel(' in line and '=' in line:
                    soon = '\n'.join(lines[number + 1 : number + 5])
                    self.assertIn('present.prepare(', soon, f'{path.name}:{number + 1}')

    def test_nothing_uses_transparency_to_appear(self):
        for path in UI.rglob('*.py'):
            if path.name != 'present.py':
                self.assertNotIn("'-alpha'", path.read_text(encoding='utf-8'), path.name)


class Elsewhere(unittest.TestCase):
    def test_fonts_are_only_touched_on_windows(self):
        import sys

        if sys.platform == 'win32':
            self.assertEqual(fonts.open_all(['Segoe UI', 'Arial']), 2)
            self.assertGreaterEqual(fonts.idle_seconds(), 0)
        else:
            self.assertEqual((fonts.open_all(['Arial']), fonts.idle_seconds()), (0, 0.0))

    def test_an_ordinary_object_is_never_waiting_to_appear(self):
        self.assertFalse(present.pending(object()))


if __name__ == '__main__':
    unittest.main()
