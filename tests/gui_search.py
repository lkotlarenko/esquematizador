"""Procurar receitas (Ctrl+F): find a recipe from another day and open it there."""

import json
import tempfile
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path

from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        days = home / 'days'
        days.mkdir()
        earlier = (date.today() - timedelta(days=40)).isoformat()
        recent = (date.today() - timedelta(days=2)).isoformat()
        base = {'status': 'review', 'description': '', 'ingredients': '2 ovos', 'evidence': [], 'note': ''}
        (days / f'{earlier}.json').write_text(
            json.dumps([dict(base, id='abcdefghijk', name='Pudim de leite', channel='Doces da Vó')]),
            encoding='utf-8',
        )
        (days / f'{recent}.json').write_text(
            json.dumps([dict(base, id='ABCDEFGHIJK', name='Pão de queijo', channel='Cozinha')]),
            encoding='utf-8',
        )
        root = tk.Tk()
        a = App(root, home)
        root.update()
        # Ctrl+F is bound (⌘F too on a Mac); a hidden test window can't receive real key presses everywhere.
        assert root.bind('<Control-f>')
        a.search_window()
        root.update()
        assert a.search_dialog.winfo_exists()
        assert a.search_results.size() == 1  # empty search: this week only
        assert 'Pão de queijo' in a.search_results.get(0)
        a.search_query.set('PUDIM vo')  # case and accents don't matter
        root.after(400)
        for _ in range(30):
            root.update()
            root.after(20)
        assert a.search_results.size() == 1, a.search_results.get(0, 'end')
        assert 'Pudim de leite · Doces da Vó' in a.search_results.get(0)
        a.search_open()
        root.update()
        assert a.iso == earlier
        assert a.current == 'abcdefghijk'
        assert not a.search_dialog.winfo_exists()
        a.close()
    print('Search: this week by default, accents ignored, opens the recipe on its day OK')


if __name__ == '__main__':
    main()
