"""Run the end-to-end GUI scripts (tests/gui_*.py) under pytest.

They drive the real Tk window with mocked network calls. Each script runs in its
own process, so a failure can never leave windows (or an input grab) behind for
the next one. They need Tk and a display: CI runs them under ``xvfb-run`` on
Linux and natively on Windows. Locally they are skipped when either is missing.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

tk = pytest.importorskip('tkinter', reason='Tk is not installed')
ROOT = Path(__file__).resolve().parent.parent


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
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', ESQUEMATIZADOR_DEBUG='1')
    result = subprocess.run(
        [sys.executable, '-m', f'tests.{name}'],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, f'{name} failed:\n{result.stdout}\n{result.stderr}'
