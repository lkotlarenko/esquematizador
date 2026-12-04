"""The ⋯ Mais opções panel (groups with headings, readable in every colour scheme, opens and closes
cleanly, runs the action clicked) and disabled buttons that fade instead of Windows' grey etching."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App
from receitas.ui.layout.header import MENU_COLUMNS, MENU_GROUPS
from receitas.ui.menu_panel import MIN_DISABLED_CONTRAST, contrast, readable_disabled
from receitas.ui.theme.palette import SEASON_PALETTES, palette_for, seasonal_palette


def settle(root, seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def main():
    # Readable in light, dark, high contrast and every special week.
    for dark in (False, True):
        for high in (False, True):
            for season in (None, *SEASON_PALETTES):
                c = seasonal_palette(palette_for(dark, high), season, dark)
                where = (dark, high, season)
                assert contrast(c['ink'], c['surface']) >= 7, where  # actions
                assert contrast(c['ink'], c['select']) >= 4.5, where  # the row under the pointer
                assert contrast(c['muted'], c['surface']) >= 4.5, where  # group headings
                faded = readable_disabled(c['disabled_ink'], c['ink'], c['surface'])
                assert contrast(faded, c['surface']) >= MIN_DISABLED_CONTRAST, where
                assert contrast(faded, c['surface']) < contrast(c['ink'], c['surface']), (
                    'still looks unavailable'
                )

    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1200x800')
        settle(root)
        menu = a.menu
        headings = [e.label for e in menu.entries if e.heading]
        assert headings == [name for column in MENU_COLUMNS for name in column]
        assert len(menu.columns) == len(MENU_COLUMNS)
        every = {key for _, items in MENU_GROUPS for key, _ in items}
        assert every == set(a.menu_actions) | set(a.extra_actions), 'every action is in the panel'
        assert a.more.cget('text') == 'Mais opções'

        # Opens under the button, inside the screen; Escape and a click outside close it.
        a.more.invoke()
        settle(root)
        assert menu.is_open()
        w = menu.window
        assert w.winfo_rootx() >= 0 and w.winfo_rootx() + w.winfo_width() <= w.winfo_screenwidth()
        # Escape goes wherever the keyboard is (the panel, or the main window where the
        # desktop never gives a borderless panel the keyboard, as on macOS).
        (root.focus_get() or w).event_generate('<Escape>')
        settle(root)
        if menu.is_open():
            root.event_generate('<Escape>')
            settle(root)
        assert not menu.is_open()
        a.more.invoke()
        settle(root)
        a.more.invoke()  # the button closes it again
        settle(root)
        assert not menu.is_open()

        # A click runs the action and closes the panel; disabled actions do nothing.
        ran = []
        about = a.menu_actions['about']
        menu.entries[about].command = lambda: ran.append('about')
        menu.open()
        settle(root)
        menu.entries[about].widget.event_generate('<ButtonRelease-1>')
        settle(root)
        assert ran == ['about'] and not menu.is_open()
        a.update_controls()
        approve = a.menu_actions['approveall']
        assert menu.entrycget(approve, 'state') == 'disabled'
        menu.entries[approve].command = lambda: ran.append('approve')
        menu.invoke(approve)
        assert ran == ['about']
        menu.open()
        settle(root)
        assert str(menu.entries[approve].widget.cget('fg')) == menu.colors()['disabled']
        menu.close()

        # Disabled buttons: each icon has its own faded copy (no Windows grey etching).
        for button in (a.runbtn, a.pastebtn, a.exportbtn, a.settings_btn, a.more, a.printbtn):
            spec = [str(x) for x in button.tk.splitlist(button.cget('image'))]
            assert len(spec) == 3 and spec[1] == 'disabled', (str(button), spec)
            assert spec[0] != spec[2]
        a.busy = True
        for w in a.lockables:
            w.configure(state='disabled')
        settle(root)
        assert 'disabled' in str(a.runbtn.state())
        with patch.object(a, 'process') as process:
            a.runbtn.invoke()
        process.assert_not_called()
        a.busy = False
        for w in a.lockables:
            w.configure(state='normal')
        a.close()
    print('gui_menu_and_buttons ok')


if __name__ == '__main__':
    main()
