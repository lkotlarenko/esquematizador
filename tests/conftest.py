"""Shared pytest setup: every test starts with YouTube's page queue fresh and without pauses.

The queue (``receitas.services.pace.YOUTUBE``) lives for the whole program, like in the app, so
a pause YouTube "asked for" in one test would otherwise carry over to the next; and its 1.5 s
between visits would only make the tests slow. Tests of the queue itself use their own ``Lane``.
"""

import pytest

from receitas.services import pace


@pytest.fixture(autouse=True)
def _fresh_youtube_queue():
    pace.YOUTUBE.reset()
    pace.YOUTUBE.gap_s = 0.0
    yield
    pace.YOUTUBE.reset()
