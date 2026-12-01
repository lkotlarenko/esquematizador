"""Every window must settle: no endless resize loops (text re-wrapping ↔ widget size chasing each other).

Two such loops slipped through before (auto-hiding scrollbars in 3.7, welcome-step wrapping in 3.8);
each one froze the window on some screens. This opens the main windows at several sizes and text
scalings and checks that, after a moment, nothing is resizing any more.
"""

import collections
import faulthandler
import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.domain.parsing import parse_email
from receitas.ui.app import App


def quiet_after(root, counter, seconds=1.5, window=0.4):
    """Pump events; True if no Configure event happened during the last ``window`` seconds."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.005)
    before = sum(counter.values())
    end = time.monotonic() + window
    while time.monotonic() < end:
        root.update()
        time.sleep(0.005)
    return sum(counter.values()) - before


def main():
    faulthandler.dump_traceback_later(100, exit=True)
    for scale in (1.0, 1.25, 1.5):
        with tempfile.TemporaryDirectory() as d:
            root = tk.Tk()
            root.tk.call('tk', 'scaling', 96 * scale / 72)
            a = App(root, Path(d))
            counter = collections.Counter()
            root.bind_all('<Configure>', lambda e, c=counter: c.update([str(e.widget)]), add='+')
            for size in ('1100x760', '1366x728', '900x600', '1280x840', '800x900'):
                root.geometry(size)
                busy = quiet_after(root, counter)
                assert busy == 0, (scale, size, 'main window still resizing', counter.most_common(3))
            a.rows = parse_email('\n'.join(f'https://youtu.be/{i:011d} (Receita {i})' for i in range(8)))[0]
            a.refresh()
            a.update_view()
            assert quiet_after(root, counter) == 0, (scale, 'with recipes', counter.most_common(3))
            for opener, name in (
                (lambda app=a: app.settings_window('appearance'), 'settings_dialog'),
                (a.stats_window, 'stats_dialog'),
                (a.template_editor, 'template_window'),
            ):
                opener()
                assert quiet_after(root, counter, seconds=2.0) == 0, (scale, name, counter.most_common(3))
                window = getattr(a, name)
                window = getattr(window, 'window', window)
                if window.winfo_exists():
                    if name == 'template_window':
                        a.template_window.close()
                    else:
                        window.destroy()
            a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
