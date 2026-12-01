"""Limpar lista always goes back to the welcome screen, at once; Desfazer brings the list back.

Before 3.10 clearing never re-laid the screen out: the empty list frame stayed until something
else (resizing the window, pasting) happened to do it. Each check here runs right after the click,
before Tk processes any other event, so nothing else can hide the problem.
"""

import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.domain.parsing import parse_email
from receitas.ui.app import App

LINKS = '\n'.join(f'https://youtu.be/Abc123xyz_{i} (Receita {i})' for i in range(4))


def settle(root, n=10):
    for _ in range(n):
        root.update()
        time.sleep(0.01)


def welcome_shown(a):
    return bool(a.welcome.winfo_manager()) and not a.content.winfo_manager() and not a.rows


def list_shown(a, count):
    return bool(a.content.winfo_manager()) and not a.welcome.winfo_manager() and len(a.rows) == count


def add(a, root):
    a.rows = parse_email(LINKS)[0]
    a.persist()
    a.refresh()
    a.update_view()


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1180x780')
        a.settings['reduce_motion'] = False
        settle(root)
        assert welcome_shown(a)

        # 1. Plain clear, checked before any other event runs.
        add(a, root)
        settle(root)
        assert list_shown(a, 4)
        a.clear_list()
        assert welcome_shown(a), 'stuck on the empty list'
        assert a.recipes.cards == {} and a.recipes.order == []
        undo = a.toaster.active[-1]['action']
        settle(root)
        assert welcome_shown(a)

        # 2. Desfazer brings the same recipes back, on the list screen.
        undo()
        assert list_shown(a, 4), 'Desfazer did not bring the list back'
        settle(root)

        # 3. Rapid: clear right after the cards were made (nothing painted yet), twice in a row.
        a.clear_list()
        add(a, root)
        a.clear_list()
        assert welcome_shown(a)
        a.clear_list()  # nothing left: does nothing, stays on the welcome screen
        assert welcome_shown(a)
        settle(root, 30)
        assert welcome_shown(a) and not a.motion.running

        # 4. With a recipe open in the review panel, on a small window, with the summary card.
        add(a, root)
        a.summary = {'icon': 'check', 'title': 'Pronto', 'text': '4 prontas', 'review': False, 'export': 0}
        a.show_summary()
        root.geometry('900x700')
        settle(root, 20)
        a.recipes.selection_set(a.rows[1]['id'])
        settle(root)
        assert a.current is not None
        a.clear_list()
        assert welcome_shown(a) and a.current is None and not a.summary_card.winfo_manager()
        assert not a.review_panel.winfo_ismapped() or not a.content.winfo_manager()
        a.toaster.active[-1]['action']()
        assert list_shown(a, 4)
        settle(root, 20)
        a.close()
    print('Clear list: welcome screen at once, rapid clears, open recipe, small window and Desfazer OK')


if __name__ == '__main__':
    main()
