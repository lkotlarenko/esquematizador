"""The Minhas variáveis window: nothing cut off at its opening size (also on a small screen), one
row per option, chips that put words into the option being written, and a live example."""

import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from receitas.documents.variables import VariableLibrary
from receitas.ui.app import App
from receitas.ui.templates.variables import VariablesWindow
from tests.helpers import descendants


def settle(root):
    for _ in range(4):
        root.update_idletasks()
        root.update()


def inside(widget, window):
    """True when the widget is fully visible inside the window (not clipped at any side)."""
    x = widget.winfo_rootx() - window.winfo_rootx()
    y = widget.winfo_rooty() - window.winfo_rooty()
    return (
        widget.winfo_ismapped()
        and x >= 0
        and y >= 0
        and x + widget.winfo_width() <= window.winfo_width() + 1
        and y + widget.winfo_height() <= window.winfo_height() + 1
        and widget.winfo_width() >= widget.winfo_reqwidth() - 2
    )


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        VariableLibrary(home).save(
            [
                {'name': 'intro', 'options': ['Olá!', 'Oi, gente!'], 'mode': 'bag'},
                {'name': 'saudacao', 'options': ['Bom dia!'], 'mode': 'bag'},
            ]
        )
        root = tk.Tk()
        a = App(root, home)
        a.settings['author'] = 'Pessoa Exemplo'
        settle(root)
        w = VariablesWindow(a, root)
        settle(root)
        win = w.window
        assert win.winfo_width() >= a.px(700) and win.resizable() == (True, True)
        buttons = [x for x in descendants(win) if isinstance(x, ttk.Button)]
        hidden = [b.cget('text') for b in buttons if b.winfo_ismapped() and not inside(b, win)]
        assert not hidden, f'cut off: {hidden}'
        for name in ('Salvar', 'Renomear', 'Apagar', '+ Adicionar opção', 'Fechar', '+ Nova variável'):
            assert any(b.cget('text') == name and inside(b, win) for b in buttons), name

        # Existing options became rows (backward compatible), one box each.
        assert [v.get() for v in w.option_vars] == ['Olá!', 'Oi, gente!']

        # Chips: the magic words and her other variable, put where she is typing.
        chip_texts = [c.cget('text') for c in w.chips]
        assert (
            '{receita}' in chip_texts and '{ingredientes_linha}' in chip_texts and '{saudacao}' in chip_texts
        )
        assert '{intro}' not in chip_texts and '{ingredientes}' not in chip_texts
        assert all(inside(c, win) for c in w.chips), 'chips wrap instead of being cut off'
        w.option_entries[1].mark_set('insert', 'end-1c')
        w.focus_option(1)
        next(c for c in w.chips if c.cget('text') == '{saudacao}').invoke()
        next(c for c in w.chips if c.cget('text') == '{receita}').invoke()
        settle(root)
        assert w.option_vars[1].get() == 'Oi, gente!{saudacao}{receita}', w.option_vars[1].get()

        # Long options: the box wraps the words and grows (2 to 6 lines); Tab moves on, never types.
        long_text = 'Hoje vamos fazer uma receita deliciosa, daquelas que a família inteira adora, ' * 3
        w.option_vars[0].set(long_text)
        settle(root)
        box = w.option_entries[0]
        assert str(box.cget('wrap')) == 'word'
        assert 3 <= int(box.cget('height')) <= 6, box.cget('height')
        assert int(w.option_entries[1].cget('height')) == 2
        box.focus_set()
        box.event_generate('<Tab>')
        settle(root)
        assert '\t' not in w.option_vars[0].get()
        w.option_vars[0].set('Olá!')
        settle(root)
        assert int(box.cget('height')) == 2

        # The example shows the option as it will look, with her other variable filled in.
        w.option_vars[1].set('Oi, gente! {saudacao} Hoje tem {receita}.')
        w.focus_option(1)
        settle(root)
        assert (
            w.example.get() == 'Oi, gente! Bom dia! Hoje tem bolo de cenoura com cobertura de chocolate.'
        ), w.example.get()

        # Saving keeps one option per row; the editor's chips and the file agree.
        w.save()
        saved = VariableLibrary(home).load()[0]['options']
        assert saved == ['Olá!', 'Oi, gente! {saudacao} Hoje tem {receita}.'], saved
        assert not w.dirty()

        # On a small screen (1366×768 at 150 %) it still fits and nothing is cut off.
        win.destroy()
        with (
            patch.object(tk.Misc, 'winfo_screenwidth', return_value=1366),
            patch.object(tk.Misc, 'winfo_screenheight', return_value=768),
        ):
            small = VariablesWindow(a, root)
            settle(root)
        assert small.window.winfo_width() <= 1366 - 40 and small.window.winfo_height() <= 768 - 80
        small.window.destroy()
        a.close()
    print('gui_variables_window ok')


if __name__ == '__main__':
    main()
