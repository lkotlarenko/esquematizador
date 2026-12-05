"""Windows repaint batching: painting held during the changes, one repaint after, never stuck."""

import tkinter
import unittest

from receitas.ui import redraw


class FakeWidget:
    def __init__(self, viewable=True):
        self.viewable = viewable
        self.idle = 0

    def winfo_viewable(self):
        return self.viewable

    def winfo_id(self):
        return 4242

    def update_idletasks(self):
        self.idle += 1


class FakeUser32:
    def __init__(self):
        self.calls = []

    def SendMessageW(self, handle, message, wparam, lparam):  # noqa: N802 (Windows name)
        self.calls.append(('redraw', wparam))

    def RedrawWindow(self, handle, rect, region, flags):  # noqa: N802
        self.calls.append(('paint', flags))


class Batched(unittest.TestCase):
    def test_painting_held_then_one_repaint(self):
        api, widget = FakeUser32(), FakeWidget()
        with redraw.batched(widget, user32=api):
            api.calls.append(('change', None))
        self.assertEqual(
            api.calls, [('redraw', 0), ('change', None), ('redraw', 1), ('paint', redraw.REDRAW_FLAGS)]
        )
        self.assertEqual(widget.idle, 1)  # the layout ran while painting was held

    def test_nested_blocks_pause_and_resume_once(self):
        api, widget = FakeUser32(), FakeWidget()
        with redraw.batched(widget, user32=api), redraw.batched(widget, user32=api):
            pass
        self.assertEqual([c for c in api.calls if c[0] == 'redraw'], [('redraw', 0), ('redraw', 1)])
        self.assertEqual(redraw._held, {})

    def test_an_error_inside_never_leaves_painting_off(self):
        api, widget = FakeUser32(), FakeWidget()
        with self.assertRaises(ValueError), redraw.batched(widget, user32=api):
            raise ValueError
        self.assertEqual(api.calls[-2:], [('redraw', 1), ('paint', redraw.REDRAW_FLAGS)])
        self.assertEqual(redraw._held, {})

    def test_a_window_closed_inside_the_block_is_fine(self):
        class Closed(FakeWidget):
            def update_idletasks(self):
                raise tkinter.TclError('bad window path name')

        api = FakeUser32()
        with redraw.batched(Closed(), user32=api):
            pass
        self.assertEqual(api.calls[-2:], [('redraw', 1), ('paint', redraw.REDRAW_FLAGS)])
        self.assertEqual(redraw._held, {})

    def test_hidden_window_or_other_systems_just_run_the_changes(self):
        api = FakeUser32()
        with redraw.batched(FakeWidget(viewable=False), user32=api):
            pass
        self.assertEqual(api.calls, [])
        ran = []
        with redraw.batched(FakeWidget()):  # no Windows here: nothing to hold
            ran.append(True)
        self.assertEqual(ran, [True])


if __name__ == '__main__':
    unittest.main()
