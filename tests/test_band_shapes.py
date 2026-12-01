"""Shapes and colours behind the seasonal band and the polish (pure functions, no window)."""

import math
import unittest

from receitas.ui.seasonal import heart, sag, star, turned_rect
from receitas.ui.theme.palette import mix_colour


class Colours(unittest.TestCase):
    def test_mix_colour_ends_and_middle(self):
        self.assertEqual(mix_colour('#000000', '#ffffff', 0), '#000000')
        self.assertEqual(mix_colour('#000000', '#ffffff', 1), '#ffffff')
        self.assertEqual(mix_colour('#000000', '#ffffff', 0.5), '#808080')
        self.assertEqual(mix_colour('#b3263a', '#b3263a', 0.7), '#b3263a')

    def test_mix_colour_is_clamped(self):
        self.assertEqual(mix_colour('#102030', '#ffffff', -1), '#102030')
        self.assertEqual(mix_colour('#102030', '#ffffff', 3), '#ffffff')


class Shapes(unittest.TestCase):
    def test_star_is_centred_with_the_given_radius(self):
        points = star(50, 20, 6)
        xs, ys = points[0::2], points[1::2]
        self.assertEqual(len(points), 16)
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (44, 56, 14, 26))

    def test_turned_rect_keeps_its_size(self):
        for angle in (0.0, 0.7, math.pi / 2):
            p = turned_rect(10, 10, 8, 4, angle)
            corners = list(zip(p[0::2], p[1::2], strict=True))
            sides = [math.dist(corners[i], corners[(i + 1) % 4]) for i in range(4)]
            self.assertAlmostEqual(sides[0], 8)
            self.assertAlmostEqual(sides[1], 4)
            self.assertAlmostEqual(sum(x for x, _ in corners) / 4, 10)

    def test_heart_fits_its_size_and_is_symmetric(self):
        p = heart(0, 0, 20)
        xs = p[0::2]
        self.assertAlmostEqual(max(xs), -min(xs), places=6)
        self.assertLessEqual(max(xs) - min(xs), 20)
        self.assertGreater(max(xs) - min(xs), 15)

    def test_string_hangs_between_hooks(self):
        self.assertEqual(sag(0, 100, 2, 6), 2)
        self.assertAlmostEqual(sag(50, 100, 2, 6), 8)
        self.assertAlmostEqual(sag(100, 100, 2, 6), 2)


if __name__ == '__main__':
    unittest.main()
