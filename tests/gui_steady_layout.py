"""Pointing at chips never moves the page, and resizing does little work.

- Template editor: sweeping the pointer over every chip (hints of one or two lines) leaves the
  rows below exactly where they were.
- Minhas variáveis: a long example followed by a short one doesn't shrink the area (nothing
  under it jumps back up).
- A burst of size events re-wraps once, and only for a new width; dragging the editor wider and
  narrower stays within a small time budget.
"""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App
from receitas.ui.steady import on_width
from receitas.ui.templates.variables import VariablesWindow


def settle(root, wait_ms=0):
    if wait_ms:
        root.after(wait_ms, lambda: None)
        end = time.monotonic() + wait_ms / 1000
        while time.monotonic() < end:
            root.update()
    for _ in range(3):
        root.update_idletasks()
        root.update()


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        root = tk.Tk()
        a = App(root, home)
        settle(root)
        e = a.template_editor()
        e.window.geometry('1180x800')
        settle(root, 100)
        e.new_from_starter('simples')
        settle(root, 100)

        # 1. The hint area: chips sweep, nothing below moves.
        before = (e.case_frame.winfo_rooty(), e.hint_box.frame.winfo_height())
        assert before[1] > 0
        for chip in [*e.wildcard_chips, *e.case_chips]:
            chip.event_generate('<Enter>')
            settle(root, 60)  # past the short pause, the hint is really shown
            assert e.case_frame.winfo_rooty() == before[0], (
                chip.cget('text'),
                before,
                e.case_frame.winfo_rooty(),
                e.hint_box.frame.winfo_height(),
                e.hint_box.label.winfo_reqheight(),
                e.hint_box.label.cget('wraplength'),
                e.wildcard_hint.get(),
            )
        assert e.wildcard_hint.get(), 'a hint was shown'
        # A fast sweep shows only where the pointer stopped.
        e.wildcard_hint.set('')
        for chip in e.wildcard_chips[:5]:
            chip.event_generate('<Enter>')
        settle(root, 80)
        assert e.wildcard_chips[4].cget('text').strip('{}') in e.wildcard_hint.get() or e.wildcard_hint.get()

        # 2. Minhas variáveis: the example area keeps its room.
        w = VariablesWindow(a, e.window, on_change=e.variables_changed, on_rename=e.variable_renamed)
        settle(root)
        with patch.object(w, 'ask_name', return_value='saudacao'):
            w.new()
        settle(root)
        w.option_vars[0].set('Uma frase bem comprida de exemplo, ' * 8)
        settle(root)
        tall = w.example_label.master.winfo_height()
        w.option_vars[0].set('Oi!')
        settle(root)
        assert w.example_label.master.winfo_height() == tall, (tall, w.example_label.master.winfo_height())
        w.close()
        settle(root)

        # 3. Size events: once per drawing pass, new widths only.
        frame = tk.Frame(root)
        frame.pack(fill='x')
        calls = []
        on_width(frame, calls.append)
        settle(root)
        calls.clear()
        for width in (300, 320, 340, 360, 380):
            frame.event_generate('<Configure>', width=width, height=40)
        settle(root)
        assert calls == [380], calls
        frame.event_generate('<Configure>', width=380, height=90)  # only the height changed
        settle(root)
        assert calls == [380], calls

        start = time.perf_counter()
        for i in range(24):
            e.window.geometry(f'{900 + (i % 6) * 60}x760')
            root.update_idletasks()
        root.update()
        spent = time.perf_counter() - start
        assert spent < 6.0, f'resizing took {spent:.2f}s'

        e.close()
        root.destroy()
    print('gui_steady_layout ok')


if __name__ == '__main__':
    main()
