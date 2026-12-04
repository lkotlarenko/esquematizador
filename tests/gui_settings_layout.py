"""Configurações: grouped with a heading per group, every text inside the page (long switch and
option texts wrap instead of being cut), and clicking a switch's words flips it."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from receitas.ui.app import App
from receitas.ui.settings.window import TABS
from tests.helpers import descendants, switch_text


def settle(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        settle(root)
        a.settings_window('routine')
        settle(root)
        w = a.settings_dialog
        assert w.resizable() == (True, True)
        tabs = a.settings_tabs
        for index, (key, _label) in enumerate(TABS):
            tabs.select(index)
            settle(root, 0.15)
            page = tabs.pages[index]
            right = page.winfo_rootx() + page.winfo_width()
            for label in descendants(page):
                if (
                    isinstance(label, ttk.Label)
                    and label.winfo_ismapped()
                    and str(label.cget('text')).strip()
                ):
                    end = label.winfo_rootx() + label.winfo_width()
                    assert end <= right + 2, (key, label.cget('text')[:40], end, right)
                    assert label.winfo_width() >= label.winfo_reqwidth() - 2, (key, label.cget('text')[:40])
        tabs.select(0)
        settle(root)
        routine = tabs.pages[0]
        headings = [
            x.cget('text')
            for x in descendants(routine)
            if isinstance(x, ttk.Label) and str(x.cget('style')) == 'CardTitle.TLabel'
        ]
        assert headings[:4] == [
            'Onde guardar os documentos',
            'Como trabalhar',
            'Avisos',
            'Cópia de segurança',
        ], headings
        switch = next(
            x
            for x in descendants(routine)
            if isinstance(x, ttk.Checkbutton) and switch_text(x).startswith('Criar os documentos sozinho')
        )
        before = a.settings['auto_generate']
        switch.label.event_generate('<Button-1>')
        settle(root)
        assert 'selected' in switch.state() if not before else 'selected' not in switch.state()
        w.destroy()
        a.close()
    print('gui_settings_layout ok')


if __name__ == '__main__':
    main()
