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


class _NoInternet(OSError):
    """A test tried to reach the internet: every service must be faked in the unit tests."""


@pytest.fixture(autouse=True)
def _no_internet(monkeypatch, request):
    """Unit tests never leave this computer (a real visit is slow and fails at random on CI).

    Local connections (127.0.0.1, a Unix socket for the GUI display) stay allowed.
    """
    import socket

    tried: list[str] = []
    real_connect = socket.socket.connect

    def connect(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if isinstance(host, str) and host not in ('127.0.0.1', '::1', 'localhost') and '/' not in host:
            tried.append(host)
            raise _NoInternet(f'{request.node.nodeid} tried to reach {host}')
        return real_connect(self, address)

    def lookup(host, *args, **kwargs):
        if host not in ('127.0.0.1', '::1', 'localhost', None):
            tried.append(str(host))
            raise _NoInternet(f'{request.node.nodeid} tried to look up {host}')
        return real_lookup(host, *args, **kwargs)

    real_lookup = socket.getaddrinfo
    monkeypatch.setattr(socket.socket, 'connect', connect)
    monkeypatch.setattr(socket, 'getaddrinfo', lookup)
    yield
    # The app turns a failed visit into a calm message, so the test itself may still pass:
    # fail it here, naming where it tried to go.
    assert not tried, f'this test tried to use the internet: {sorted(set(tried))}'
