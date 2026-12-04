"""Switching views redraws only what changed (no repeated layout passes, no flicker on Windows).

- The main window: asking for the same view twice places nothing again and changes no text.
- Configurações: clicking the section already open touches nothing; another section restyles
  only the two buttons involved.
"""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App
from receitas.ui.layout.content import _pair


def settle(root, seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def counting(widget, name, calls):
    original = getattr(widget, name)

    def wrapper(*args, **kwargs):
        calls.append((str(widget), name))
        return original(*args, **kwargs)

    return patch.object(widget, name, wrapper)


def main():
    assert _pair(5) == (5, 5) and _pair((0, 18)) == (0, 18) and _pair('0 18') == (0, 18)
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1200x800')
        settle(root)

        # The same view again: nothing re-placed, no label rewritten.
        a.update_view()
        settle(root)
        calls = []
        watched = [
            counting(a.list_panel, 'grid', calls),
            counting(a.review_panel, 'grid', calls),
            counting(a.header_title, 'configure', calls),
            counting(a.compose_title, 'configure', calls),
            counting(a.placeholder, 'configure', calls),
        ]
        for w in watched:
            w.start()
        a.update_view()
        a.update_view()
        for w in watched:
            w.stop()
        assert calls == [], calls

        # A panel placed differently is placed again (the helper still does its job).
        holder = tk.Toplevel(root)
        frame = tk.Frame(holder)
        a._grid(frame, row=0, column=0, sticky='nsew')
        assert frame.grid_info()['column'] == 0
        a._grid(frame, row=0, column=1, sticky='nsew', padx=(4, 0))
        assert int(frame.grid_info()['column']) == 1
        holder.destroy()

        # Configurações: the open section clicked again touches nothing.
        a.settings_window()
        settle(root)
        tabs = a.settings_tabs
        calls = []
        watched = [counting(b, 'configure', calls) for b in tabs.buttons]
        watched += [counting(p, 'pack', calls) for p in tabs.pages]
        for w in watched:
            w.start()
        tabs.select(tabs.current)
        assert calls == [], calls
        tabs.select(1 if tabs.current == 0 else 0)
        for w in watched:
            w.stop()
        assert len([c for c in calls if c[1] == 'configure']) == 2, calls
        assert len([c for c in calls if c[1] == 'pack']) == 1, calls
        root.destroy()
    print('gui_view_switches ok')


if __name__ == '__main__':
    main()
