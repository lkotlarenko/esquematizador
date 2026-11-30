"""Animation helpers: easing math, one timer that stops by itself, instant with 'Menos animação'."""

import unittest

from receitas.ui.motion import Motion, ease_in_cubic, ease_in_out, ease_out_cubic, mix


class FakeRoot:
    def __init__(self):
        self.jobs = []

    def after(self, ms, fn):
        self.jobs.append(fn)
        return len(self.jobs)

    def run_one(self):
        fn = self.jobs.pop(0)
        fn()


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class Easing(unittest.TestCase):
    def test_ends_and_shape(self):
        for ease in (ease_out_cubic, ease_in_cubic, ease_in_out):
            self.assertEqual(ease(0), 0)
            self.assertEqual(ease(1), 1)
            self.assertEqual(ease(-1), 0)
            self.assertEqual(ease(2), 1)
        self.assertGreater(ease_out_cubic(0.5), 0.5)  # fast start, gentle stop
        self.assertLess(ease_in_cubic(0.5), 0.5)
        self.assertAlmostEqual(ease_in_out(0.5), 0.5)
        self.assertEqual(mix(10, 20, 0.5), 15)


class Scheduler(unittest.TestCase):
    def test_runs_to_the_end_then_stops(self):
        root, clock, seen, done = FakeRoot(), Clock(), [], []
        motion = Motion(root, clock=clock)
        motion.tween(0, 100, 200, seen.append, lambda: done.append(True))
        self.assertTrue(motion.running)
        clock.now = 0.1
        root.run_one()
        self.assertTrue(0 < seen[-1] < 100)
        clock.now = 0.25
        root.run_one()
        self.assertEqual(seen[-1], 100)
        self.assertEqual(done, [True])
        self.assertFalse(motion.running)
        self.assertEqual(root.jobs, [])  # no timer left behind

    def test_reduced_motion_is_instant(self):
        root, seen, done = FakeRoot(), [], []
        Motion(root, reduced=lambda: True).tween(0, 50, 200, seen.append, lambda: done.append(1))
        self.assertEqual((seen, done, root.jobs), ([50], [1], []))

    def test_same_key_replaces_and_cancel(self):
        root, clock, a, b = FakeRoot(), Clock(), [], []
        motion = Motion(root, clock=clock)
        motion.tween(0, 10, 100, a.append, key='x')
        motion.tween(0, 20, 100, b.append, key='x')
        clock.now = 1
        root.run_one()
        self.assertEqual((a, b), ([], [20]))
        motion.tween(0, 5, 100, a.append, key='y')
        motion.cancel('y')
        root.run_one()
        self.assertEqual(a, [])

    def test_a_closed_widget_does_not_break_others(self):
        root, clock, seen = FakeRoot(), Clock(), []

        def broken(_):
            raise RuntimeError('widget gone')

        motion = Motion(root, clock=clock)
        motion.tween(0, 1, 100, broken)
        motion.tween(0, 1, 100, seen.append)
        clock.now = 1
        root.run_one()
        self.assertEqual(seen, [1])
        self.assertFalse(motion.running)


if __name__ == '__main__':
    unittest.main()
