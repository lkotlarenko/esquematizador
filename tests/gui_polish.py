"""Test responsiveness, calendar, help, accessibility and settings using real Tk."""

import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.storage.files import atomic_json as real_write
from receitas.ui.app import App
from receitas.ui.dialogs import GUIDE
from tests.helpers import patch_ui_writes


def descendants(w):
    for child in w.winfo_children():
        yield child
        yield from descendants(child)


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.update()
        a.keys = {'YOUTUBE_API_KEY': 'k', 'GROQ_API_KEY': 'k'}
        a.calendar_window()
        root.update()
        assert a.calendar_dialog.winfo_viewable()
        assert any(
            isinstance(x, tk.ttk.Button) and x.cget('text') == 'Hoje' for x in descendants(a.calendar_dialog)
        )
        a.calendar_dialog.destroy()
        a.help()
        root.update()
        assert a.guide_dialog.winfo_viewable()
        btn = next(
            x
            for x in descendants(a.guide_dialog)
            if isinstance(x, tk.ttk.Button) and 'Próximo' in x.cget('text')
        )
        for _ in range(len(GUIDE) - 1):
            btn.invoke()
            root.update()
        assert btn.cget('text') == 'Concluir'
        btn.invoke()
        root.update()
        assert not a.guide_dialog.winfo_exists()
        a.settings_window()
        root.update()
        w = next(x for x in root.winfo_children() if isinstance(x, tk.Toplevel))
        assert any(
            isinstance(x, tk.ttk.Button) and x.cget('text') == 'Salvar configurações' and x.winfo_viewable()
            for x in descendants(w)
        )
        w.destroy()
        a.settings.update(theme='light', font_size=16, high_contrast=True, reduce_motion=True)
        a.style()
        a.adjust_access_size()
        root.update()
        assert a.bodyfont.cget('size') == 16
        assert a.source.cget('font') == str(a.bodyfont)
        assert a.colors['bg'] == '#ffffff'
        a.rows = parse_email('https://youtu.be/ABCDEFGHIJK (Um)\nhttps://youtu.be/abcdefghijk (Dois)')[0]
        a.refresh()
        a.recipes.selection_set(a.rows[0]['id'])
        root.update()
        ready = threading.Event()
        release = threading.Event()
        write_started = threading.Event()
        writes = []

        def fetch(ids, key, **_):
            return {i: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos'} for i in ids}

        def extraction(r, s, k):
            ready.set()
            release.wait(3)
            return {
                'ingredients': '2 ovos',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'status': 'grounded',
                'note': '',
            }

        def slow_write(path, data):
            writes.append(threading.current_thread().name)
            write_started.set()
            time.sleep(0.25)
            real_write(path, data)

        ticks = []

        def pump():
            ticks.append(time.monotonic())
            if a.busy:
                root.after(20, pump)

        with (
            patch('receitas.ui.workers.youtube', fetch),
            patch('receitas.ui.workers.extract', extraction),
            patch_ui_writes(slow_write),
        ):
            a.process()
            assert ready.wait(2)
            a.recipes.selection_set(a.rows[1]['id'])
            root.update()
            assert a.current == a.rows[1]['id']
            assert a.ingredients.cget('state') == 'disabled'
            assert str(a.helpbtn.cget('state')) == 'normal'
            root.after(20, pump)
            release.set()
            deadline = time.monotonic() + 5
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            assert not a.busy and len(ticks) > 10 and writes and all(n != 'MainThread' for n in writes)
            assert all(r['status'] == 'grounded' for r in a.rows)
        a.close()
        print(
            'Polish GUI: guide navigation, calendar, visible settings footer, fonts/contrast, read-only navigation and responsive background checkpointing OK'
        )


if __name__ == '__main__':
    main()
