"""One visit to YouTube's pages at a time, with a short pause between visits.

The official YouTube API (titles, descriptions, comments) has its own key and limits. Captions and
the audio, though, come from YouTube's ordinary pages, which watch for "robot-like" traffic: several
downloads starting in the same second from one home connection is exactly what they look for.
So every caption or audio download of a search waits for its turn here, one after the other, with
``GAP_S`` seconds between them.

When YouTube does ask for a pause (its "confirm you are not a robot" check, or "too many
requests"), the rest of the search stops visiting its pages instead of insisting: insisting is what
makes a short pause last longer. A new search, or "Tentar ouvir de novo" on one recipe, tries again.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event

from receitas.services.http import Cancelled

GAP_S = 1.5  # between the end of one visit and the start of the next
POLL_S = 0.2  # how often a waiting turn looks at the Pause button


class Lane:
    """The queue every caption and audio download goes through."""

    def __init__(self, gap_s: float = GAP_S, clock: Callable[[], float] = time.monotonic) -> None:
        self.gap_s = gap_s
        self.clock = clock
        self._lock = threading.Lock()
        self._state = threading.Lock()
        self._last_end = float('-inf')
        self._blocked = ''  # why YouTube asked for a pause in this search ('' when it didn't)

    @contextmanager
    def turn(self, cancel: Event | None = None) -> Iterator[None]:
        """Wait for the previous visit to end (and the pause after it), then visit."""
        while not self._lock.acquire(timeout=POLL_S):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
        try:
            while True:
                wait = self._last_end + self.gap_s - self.clock()
                if wait <= 0:
                    break
                if cancel is not None and cancel.wait(min(wait, POLL_S)):
                    raise Cancelled()
                if cancel is None:
                    time.sleep(min(wait, POLL_S))
            yield
        finally:
            self._last_end = self.clock()
            self._lock.release()

    def block(self, detail: str) -> None:
        """YouTube asked for a pause: the rest of this search leaves its pages alone."""
        with self._state:
            self._blocked = detail or 'blocked'

    def blocked(self) -> str:
        """Why the rest of this search skips YouTube's pages ('' when it doesn't)."""
        with self._state:
            return self._blocked

    def reset(self) -> None:
        """A new search (or her own "try again"): YouTube gets a fresh chance."""
        with self._state:
            self._blocked = ''


YOUTUBE = Lane()
