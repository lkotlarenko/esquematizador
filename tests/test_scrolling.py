"""The app-wide mouse wheel: how far, and which area moves."""

import unittest
from types import SimpleNamespace

from receitas.ui import scrolling


class FakeArea:
    def __init__(self, view, master=None, registered=False):
        self.view = view
        self.master = master
        self.moved = 0
        if registered:
            scrolling.register(self)

    def yview(self):
        return self.view

    def yview_scroll(self, amount, what):
        self.moved += amount


class Units(unittest.TestCase):
    def test_windows_notches(self):
        # A mouse notch moves three lines, like Windows' own lists.
        self.assertEqual(scrolling.units(SimpleNamespace(num=0, delta=120)), -3)
        self.assertEqual(scrolling.units(SimpleNamespace(num=0, delta=-240)), 6)

    def test_mac_and_touchpads(self):
        self.assertEqual(scrolling.units(SimpleNamespace(num=0, delta=1)), -1)
        self.assertEqual(scrolling.units(SimpleNamespace(num=0, delta=-3)), 1)
        self.assertEqual(scrolling.units(SimpleNamespace(num=0, delta=-40)), 3)

    def test_x11_buttons(self):
        self.assertEqual(scrolling.units(SimpleNamespace(num=4, delta=0)), -3)
        self.assertEqual(scrolling.units(SimpleNamespace(num=5, delta=0)), 3)
        self.assertEqual(scrolling.units(SimpleNamespace(num=0, delta=0)), 0)


class Target(unittest.TestCase):
    def test_page_under_the_pointer_moves(self):
        page = FakeArea((0.0, 0.5), registered=True)
        label = SimpleNamespace(master=SimpleNamespace(master=page))
        self.assertEqual(scrolling.target(label, 1), (page, False))

    def test_inner_list_first_then_the_page(self):
        page = FakeArea((0.2, 0.6), registered=True)
        inner = FakeArea((0.0, 0.5), master=page, registered=True)
        self.assertIs(scrolling.target(inner, 1)[0], inner)  # the list can still go down
        inner.view = (0.5, 1.0)
        self.assertIs(scrolling.target(inner, 1)[0], page)  # at its end: the page moves

    def test_nothing_to_scroll(self):
        page = FakeArea((0.0, 1.0), registered=True)
        self.assertEqual(scrolling.target(page, 1), (None, False))
        unregistered = FakeArea((0.0, 0.5))
        self.assertEqual(scrolling.target(unregistered, 1), (None, False))


if __name__ == '__main__':
    unittest.main()
