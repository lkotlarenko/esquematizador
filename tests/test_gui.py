"""Run the end-to-end GUI scripts (tests/gui_*.py) under pytest.

They drive the real Tk window with mocked network calls. They need Tk and a
display: CI runs them under ``xvfb-run`` on Linux and natively on Windows.
Locally they are skipped when Tk or a display is missing.
"""

import importlib
from pathlib import Path

import pytest

tk = pytest.importorskip('tkinter', reason='Tk is not installed')


def _display_available():
    try:
        root = tk.Tk()
        root.destroy()
        return True
    except tk.TclError:
        return False


pytestmark = [pytest.mark.gui, pytest.mark.skipif(not _display_available(), reason='no display available')]

SCRIPTS = sorted(p.stem for p in Path(__file__).parent.glob('gui_*.py'))


@pytest.mark.parametrize('name', SCRIPTS)
def test_gui_script(name):
    importlib.import_module(f'tests.{name}').main()
