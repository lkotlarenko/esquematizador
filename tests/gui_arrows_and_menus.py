"""The arrows on buttons, selectors and number boxes, the menus of Modelos de documento, and the
colour squares of Aparência (always drawn, on the Modelo Padrão too)."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from receitas.ui.app import App


def settle(root, seconds=0.25):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def parts(widget):
    """The names of the pieces drawn along the middle of a widget."""
    y = widget.winfo_height() // 2
    return {str(widget.identify(x, y)) for x in range(0, widget.winfo_width(), 2)}


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        a.settings['template_tutorial_seen'] = True
        root.geometry('1200x800')
        settle(root)

        # Whatever opens something below it has the arrow; it fades with the button.
        for button in (a.more, a.daylabel):
            assert str(button.cget('style')).startswith('Down.'), button
            assert any('pointer' in p for p in parts(button)), parts(button)
        generation = a._theme_generation
        a.settings['theme'] = 'dark'
        a.style()
        settle(root)
        assert a._theme_generation > generation
        assert any('pointer' in p for p in parts(a.more)), 'the arrow follows the theme'
        a.settings['theme'] = 'light'
        a.style()
        settle(root)

        # The number box: two arrows, one above the other, that count up and down.
        window = tk.Toplevel(root)
        value = tk.StringVar(value='2')
        count = ttk.Spinbox(window, from_=1, to=9, textvariable=value, width=5)
        count.pack(padx=20, pady=20)
        settle(root)
        x = count.winfo_width() - a.px(18)
        column = [(y, str(count.identify(x, y))) for y in range(count.winfo_height())]
        up = [y for y, part in column if 'uparrow' in part]
        down = [y for y, part in column if 'downarrow' in part]
        assert up and down and max(up) < min(down), column
        for ys, expected in ((up, '3'), (down, '2')):
            y = ys[len(ys) // 2]
            count.event_generate('<Button-1>', x=x, y=y)
            count.event_generate('<ButtonRelease-1>', x=x, y=y)
            settle(root, 0.1)
            assert value.get() == expected, (value.get(), expected)
        window.destroy()

        # Modelos de documento: the program's own menus, with the keyboard too.
        ed = a.template_editor()
        settle(root, 0.5)
        menu = ed.more_menu
        rename, delete = ed.own_actions
        assert menu.entrycget(rename, 'state') == menu.entrycget(delete, 'state') == 'disabled'
        ed.more_button.invoke()
        settle(root)
        assert menu.is_open()
        assert str(menu.window).startswith(str(ed.window)), 'a menu of the dialog, not of the main window'
        menu._move(0, 1)
        first = menu.hover
        assert first is not None and first not in ed.own_actions, 'skips what is not available'
        menu._move(0, 1)
        assert menu.hover != first
        menu._move(1, 0)
        assert menu.hover in menu.columns[1]
        menu._move(-1, 0)
        assert menu.hover in menu.columns[0]
        ed.window.event_generate('<Escape>')
        settle(root)
        assert not menu.is_open() and ed.window.winfo_exists(), 'Escape closes only the menu'

        # The colour squares are drawn even while the colour is "Automática".
        ed.tabs.select(ed.look_page)
        settle(root, 0.5)
        assert ed.readonly and ed.swatches.squares
        assert all(square.find_all() for square, _ in ed.swatches.squares), 'an empty square'

        # A new model from the menu, then a part added from the other menu.
        menu._hover(menu.columns[1][1])
        menu._choose()
        settle(root, 0.5)
        assert not ed.readonly and menu.entrycget(rename, 'state') == 'normal'
        count_before = len(ed.data['sections'])
        ed.add_button.invoke()
        settle(root)
        assert ed.add_menu.is_open()
        text = next(i for i, e in enumerate(ed.add_menu.entries) if e.label == 'Texto livre')
        ed.add_menu.entries[text].widget.event_generate('<ButtonRelease-1>')
        settle(root)
        assert len(ed.data['sections']) == count_before + 1 and not ed.add_menu.is_open()
        ed.close()
        a.close()
    print('gui_arrows_and_menus ok')


if __name__ == '__main__':
    main()
