"""Run the end-to-end GUI scripts (tests/gui_*.py) under pytest.

They drive the real Tk window with mocked network calls. Each script runs in its own process,
so a failure can never leave windows (or an input grab) behind for the next one. They need Tk and
a display: CI runs them under Xvfb on Linux and natively on Windows and macOS. Locally they are
skipped when either is missing.

Speed and sturdiness (3.12):

* Where ``xvfb-run`` is available (the Linux CI runners), scripts run several at a time, each on
  its own private virtual display, so windows never compete for keyboard focus. Elsewhere they
  run one at a time on the real desktop.
* Scripts that measure timing (``SOLO``) always run alone, before the others.
* A script that fails is run once more, by itself. If it passes then, the test passes with a
  warning naming it (a busy CI machine), so a real problem still fails twice and is reported.
"""

import os
import shutil
import subprocess
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

tk = pytest.importorskip('tkinter', reason='Tk is not installed')
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = sorted(p.stem for p in Path(__file__).parent.glob('gui_*.py'))
# Timing-sensitive: measured alone so other windows can't slow them down.
SOLO = {
    'gui_window_opening',
    'gui_responsive',
    'gui_render_budget',
    'gui_layout_settles',
    'gui_batch_regression',
}
TIMEOUT = 150


def _display_available():
    try:
        root = tk.Tk()
        root.destroy()
        return True
    except tk.TclError:
        return False


pytestmark = [pytest.mark.gui, pytest.mark.skipif(not _display_available(), reason='no display available')]

XVFB = shutil.which('xvfb-run') if sys.platform.startswith('linux') else None
WORKERS = int(os.environ.get('ESQ_GUI_WORKERS', min(4, os.cpu_count() or 1))) if XVFB else 1


def run_script(name, own_display):
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE='1',
        ESQUEMATIZADOR_DEBUG='1',
        ESQ_GUI_WATCHDOG=str(TIMEOUT - 20),  # a hang prints its stack before the time limit
    )
    command = [sys.executable, '-m', f'tests.{name}']
    if own_display:
        command = [XVFB, '-a', '-s', '-screen 0 1600x1200x24', *command]
    try:
        result = subprocess.run(
            command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
        return result.returncode, result.stdout + result.stderr
    except subprocess.TimeoutExpired as exc:
        # What was printed comes back as bytes here, even in text mode.
        printed = [
            p.decode('utf-8', 'replace') if isinstance(p, bytes) else p or ''
            for p in (exc.stdout, exc.stderr)
        ]
        return -1, f'timed out after {TIMEOUT} s\n' + ''.join(printed)


@pytest.fixture(scope='session')
def gui_results():
    """Every GUI script's outcome: ``{name: (returncode, output, attempts)}``."""
    results = {}
    for name in [s for s in SCRIPTS if s in SOLO]:
        results[name] = (*run_script(name, own_display=False), 1)
    parallel = [s for s in SCRIPTS if s not in SOLO]
    if WORKERS > 1:

        def one(item):
            index, name = item
            time.sleep(0.3 * (index % WORKERS))  # start the private displays a moment apart
            return name, run_script(name, own_display=True)

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for name, (code, output) in pool.map(one, enumerate(parallel)):
                results[name] = (code, output, 1)
    else:
        for name in parallel:
            results[name] = (*run_script(name, own_display=False), 1)
    for name, (code, first, _) in list(results.items()):
        if code != 0:  # once more, alone (the first try's output is kept: it says why it failed)
            # On the same kind of display as the first try (a private one where there is xvfb-run).
            again, output = run_script(name, own_display=bool(XVFB) and name not in SOLO)
            results[name] = (again, output, 2)
            FIRST_TRIES[name] = first
    return results


FIRST_TRIES: dict[str, str] = {}


@pytest.mark.parametrize('name', SCRIPTS)
def test_gui_script(name, gui_results):
    code, output, attempts = gui_results[name]
    assert code == 0, (
        f'{name} failed (twice):\n{output}\n--- first try ---\n{FIRST_TRIES.get(name, "")[-4000:]}'
    )
    if attempts > 1:
        first = FIRST_TRIES.get(name, '')[-3000:]
        warnings.warn(f'{name} passed only on the second try. The first try said:\n{first}', stacklevel=1)
