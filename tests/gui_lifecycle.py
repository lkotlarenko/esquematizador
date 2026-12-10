"""About/credits window, and closing the app while recipes are still being fetched."""

import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.storage.files import read_json
from receitas.texts import CREDIT
from receitas.ui.app import App
from receitas.ui.credit import CreditLine
from tests.helpers import descendants


def pump(root, condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        try:
            root.update()
        except tk.TclError:
            break  # window destroyed
        time.sleep(0.01)
    return condition()


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d) / 'state'
        root = tk.Tk()
        a = App(root, home)
        root.update()

        # Credits are reachable from the menu and show the dedication.
        a.menu.invoke(a.menu_actions['about'])
        root.update()
        dialog = a.about_dialog
        texts = [str(x.cget('text')) for x in descendants(dialog) if isinstance(x, tk.ttk.Label)]
        assert CREDIT in [x.text for x in descendants(dialog) if isinstance(x, CreditLine)], texts
        assert any(t.startswith('Versão ') for t in texts)
        a.about()
        assert a.about_dialog is dialog, 'a second click reuses the open window'
        # Key events depend on window focus (unreliable on headless CI), so click Fechar.
        next(
            x for x in descendants(dialog) if isinstance(x, tk.ttk.Button) and x.cget('text') == 'Fechar'
        ).invoke()
        root.update()
        assert not dialog.winfo_exists()

        # Close while busy: pause, let running work finish, then close by itself.
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.settings['output'] = str(Path(d) / 'out')
        a.input.insert('1.0', 'https://youtu.be/abcdefghijk (Bolo)\nhttps://youtu.be/ABCDEFGHIJK (Torta)')
        entered, release = threading.Event(), threading.Event()

        def fetch(ids, key, **_):
            return {i: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos'} for i in ids}

        def extract(r, s, k):
            entered.set()
            release.wait(5)
            return {
                'ingredients': '2 ovos',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'status': 'grounded',
                'note': '',
            }

        a.settings['workers'] = 1
        with (
            patch('receitas.ui.workers.search.youtube', side_effect=fetch),
            patch('receitas.services.pipeline.extract', side_effect=extract),
            patch('receitas.ui.feedback.ask', return_value=True) as ask,
        ):
            a.process()
            assert pump(root, entered.is_set), 'first recipe started'
            a.close()
            assert ask.called and a.busy and a.stop.is_set(), 'asked once, paused, still finishing'
            assert root.winfo_exists()
            a.close()
            assert ask.call_count == 1, 'repeated close requests do not ask again'
            release.set()
            assert pump(root, lambda: getattr(a, 'closed', False)), 'closed after the running recipe finished'
        rows = read_json(home / 'days' / f'{a.iso}.json', [])
        statuses = sorted(r['status'] for r in rows)
        assert statuses == ['grounded', 'pending'], statuses
    print('Lifecycle GUI: credits window, close while busy pauses and closes when done, history kept OK')


if __name__ == '__main__':
    main()
