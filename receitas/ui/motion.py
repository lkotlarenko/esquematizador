"""Small, cheap animations that stay smooth on Windows.

Rules (they are why redraws stay fast): one shared timer that runs only while something is
moving; each frame changes one thing on one container (a ``place`` offset, a pack padding, a
height), never re-draws images; animations are short (120–240 ms); with "Menos animação" every
change happens at once.
"""

import time

FRAME_MS = 16


def ease_out_cubic(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_in_cubic(t):
    t = min(1.0, max(0.0, t))
    return t**3


def ease_in_out(t):
    t = min(1.0, max(0.0, t))
    return 4 * t**3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def mix(start, end, fraction):
    return start + (end - start) * fraction


class Motion:
    """Runs tweens on the Tk event loop; ``reduced()`` returning True makes them instant."""

    def __init__(self, root, reduced=lambda: False, clock=time.monotonic):
        self.root = root
        self.reduced = reduced
        self.clock = clock
        self.tweens = []
        self.job = None

    @property
    def running(self):
        return self.job is not None

    def tween(self, start, end, duration_ms, step, done=None, ease=ease_out_cubic, key=None):
        """Call ``step(value)`` from ``start`` to ``end``; ``key`` replaces a tween on the same thing."""
        if key is not None:
            self.tweens = [t for t in self.tweens if t['key'] != key]
        if self.reduced() or duration_ms <= 0:
            self._safe(step, end)
            if done:
                self._safe(done)
            return
        self.tweens.append(
            {
                'start': start,
                'end': end,
                'ms': duration_ms,
                'step': step,
                'done': done,
                'ease': ease,
                'key': key,
                'began': self.clock(),
            }
        )
        if self.job is None:
            self.job = self.root.after(FRAME_MS, self._tick)

    def cancel(self, key):
        self.tweens = [t for t in self.tweens if t['key'] != key]

    def _safe(self, fn, *args):
        try:
            fn(*args)
            return True
        except Exception:  # a widget closed mid-animation: drop the tween quietly
            return False

    def _tick(self):
        self.job = None
        now = self.clock()
        current, alive = list(self.tweens), []
        for t in current:
            fraction = min(1.0, (now - t['began']) * 1000 / t['ms'])
            if not self._safe(t['step'], mix(t['start'], t['end'], t['ease'](fraction))):
                continue
            if fraction >= 1.0:
                if t['done']:
                    self._safe(t['done'])
            else:
                alive.append(t)
        # Keep what is still running, plus tweens started by a callback during this frame.
        self.tweens = alive + [t for t in self.tweens if t not in current]
        if self.tweens:
            self.job = self.root.after(FRAME_MS, self._tick)
