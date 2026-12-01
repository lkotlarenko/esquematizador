"""Small, cheap animations that stay smooth on Windows.

Rules (they are why redraws stay fast): one shared timer that runs only while something is
moving; each frame changes one thing on one container (a ``place`` offset, a pack padding, a
height), never re-draws images; animations are short (120–240 ms); with "Menos animação" every
change happens at once.
"""

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable
from typing import Any

FRAME_MS = 16


def ease_out_cubic(t: float) -> float:
    """Starts fast, settles gently (for things arriving)."""
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_in_cubic(t: float) -> float:
    """Starts gently, leaves fast (for things going away)."""
    t = min(1.0, max(0.0, t))
    return t**3


def ease_in_out(t: float) -> float:
    """Gentle at both ends."""
    t = min(1.0, max(0.0, t))
    return 4 * t**3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def mix(start: int, end: int, fraction: float) -> float:
    """The value ``fraction`` of the way from ``start`` to ``end``."""
    return start + (end - start) * fraction


class Motion:
    """Runs tweens on the Tk event loop; ``reduced()`` returning True makes them instant."""

    def __init__(
        self,
        root: tk.Misc,
        reduced: Callable[..., Any] = lambda: False,
        clock: Callable[..., Any] = time.monotonic,
    ) -> None:
        self.root = root
        self.reduced = reduced
        self.clock = clock
        self.tweens: list[dict[str, Any]] = []
        self.job: str | None = None

    @property
    def running(self) -> bool:
        """True while any tween is moving."""
        return self.job is not None

    def tween(
        self,
        start: float,
        end: float,
        duration_ms: int,
        step: Callable[..., Any],
        done: Callable[..., Any] | None = None,
        ease: Callable[..., Any] = ease_out_cubic,
        key: str | tuple[Any, ...] | None = None,
    ) -> None:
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

    def cancel(self, key: str | tuple[Any, ...]) -> None:
        """Stop the tween with this key where it is (its ``done`` is not called)."""
        self.tweens = [t for t in self.tweens if t['key'] != key]

    def _safe(self, fn: Callable[..., Any], *args: Any) -> bool:
        try:
            fn(*args)
            return True
        except Exception:  # a widget closed mid-animation: drop the tween quietly
            return False

    def _tick(self) -> None:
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


FADE_MS = 150


def fade_in(app: Any, window: tk.Toplevel, ms: int = FADE_MS) -> None:
    """Let a new window appear softly instead of popping in.

    Call it right after creating the window: it starts see-through and turns opaque on the shared
    motion timer once it is first shown. Window opacity is composited by the system, so nothing is
    redrawn. Skipped with "Menos animação" and wherever the system has no window opacity; a
    fallback makes sure no window is ever left see-through.
    """
    motion = getattr(app, 'motion', None)
    if motion is None or motion.reduced():
        return
    try:
        window.attributes('-alpha', 0.0)
        if float(window.attributes('-alpha')) > 0.01:
            return  # this system can't make windows see-through: the window just appears
    except (tk.TclError, ValueError):
        return
    started = [False]

    def opaque() -> None:
        try:
            if window.winfo_exists():
                window.attributes('-alpha', 1.0)
        except tk.TclError:
            pass

    def begin(_event: tk.Event | None = None) -> None:
        if started[0]:
            return
        started[0] = True
        motion.tween(
            0.0, 1.0, ms, lambda v: window.attributes('-alpha', v), done=opaque, key=('fade', str(window))
        )

    window.bind('<Map>', begin, add='+')
    window.after(ms + 900, opaque)  # never left see-through, even if the tween was dropped
