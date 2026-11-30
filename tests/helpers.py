"""Shared test helpers."""

from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def patch_ui_writes(*args, **kwargs):
    """Patch history writes in both the main window and the background workers."""
    with (
        patch('receitas.ui.history.atomic_json', *args, **kwargs) as mock,
        patch('receitas.ui.workers.atomic_json', mock),
    ):
        yield mock
