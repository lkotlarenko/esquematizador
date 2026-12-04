"""Left open past midnight: the window follows the new day (paste text comes along), says so
calmly, and never moves away from a day she picked herself or while something is running."""

import tempfile
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path

from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.update()
        today = a.iso
        tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
        toasts = []
        original_toast = a.toast
        a.toast = lambda text, *args, **kw: (toasts.append((text, kw)), original_toast(text, *args, **kw))

        # Busy: wait, try again a minute later.
        a.busy = True
        a.watch_day(tomorrow)
        assert a.iso == today and not toasts
        a.busy = False

        a.input.insert('1.0', 'https://youtu.be/abcdefghijk')
        a.watch_day(tomorrow)
        root.update()
        assert a.iso == tomorrow, a.iso
        assert a.today_iso == tomorrow
        assert 'abcdefghijk' in a.input.get('1.0', 'end-1c')  # the paste box text came along
        assert toasts and 'novo dia' in toasts[-1][0]
        assert toasts[-1][1].get('action_label') == 'Ver ontem'

        # A day she picked herself is left alone; only "today" moves on.
        a.input.delete('1.0', 'end')
        a.change_day(today)
        root.update()
        after = (date.fromisoformat(tomorrow) + timedelta(days=1)).isoformat()
        count = len(toasts)
        a.watch_day(after)
        assert a.iso == today and a.today_iso == after and len(toasts) == count

        # A card that is only selected doesn't hold the new day back (3.12 waited forever: opening
        # a day selects the first card that needs her); an unsaved edit in the review does.
        a.change_day(after)
        root.update()
        a.input.insert('1.0', 'https://youtu.be/abcdefghijk')
        assert a.add()
        root.update()
        a.recipes.selection_set('abcdefghijk')
        root.update()
        assert a.current == 'abcdefghijk'
        later = (date.fromisoformat(after) + timedelta(days=1)).isoformat()
        a.editor_dirty = True
        a.watch_day(later)
        assert a.iso == after, 'an unsaved edit must keep the day'
        a.editor_dirty = False
        a.watch_day(later)
        root.update()
        assert a.iso == later, a.iso
        assert a.current is None
        a.close()
    print('gui_new_day ok')


if __name__ == '__main__':
    main()
