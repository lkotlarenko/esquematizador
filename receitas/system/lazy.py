"""Heavy libraries load the first time they are needed, so the window opens sooner.

A module that talks to the internet sets ``__getattr__ = requests_attribute``: ``module.requests``
then still works (the tests patch it there) without importing the library at start-up.
"""

from __future__ import annotations

from typing import Any


def requests_attribute(name: str) -> Any:
    """Module-level ``__getattr__`` that hands out the ``requests`` library on first use."""
    if name == 'requests':
        import requests

        return requests
    raise AttributeError(name)
