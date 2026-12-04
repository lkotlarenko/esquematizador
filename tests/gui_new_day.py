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

        # She picked a future day to prepare recipes ahead (tomorrow, or later): midnight never moves
        # her away from it, with or without a selected card. Only "Hoje" follows the clock.
        real_today = later
        ahead = (date.fromisoformat(real_today) + timedelta(days=3)).isoformat()
        a.change_day(ahead)
        root.update()
        assert a.iso == ahead
        next_midnight = (date.fromisoformat(real_today) + timedelta(days=1)).isoformat()
        count = len(toasts)
        for _ in range(3):
            a.watch_day(next_midnight)
            root.update()
        assert a.iso == ahead, a.iso
        assert a.today_iso == next_midnight and len(toasts) == count
        # Picking exactly "tomorrow" and staying there through midnight: still her choice.
        tomorrow2 = (date.fromisoformat(next_midnight) + timedelta(days=1)).isoformat()
        a.change_day(tomorrow2)
        root.update()
        a.watch_day(tomorrow2)
        root.update()
        assert a.iso == tomorrow2 and len(toasts) == count  # no "novo dia" notice, no jump
        # Once that day has really arrived she is on "Hoje", so the following midnight moves on as usual.
        after_that = (date.fromisoformat(tomorrow2) + timedelta(days=1)).isoformat()
        a.watch_day(after_that)
        root.update()
        assert a.iso == after_that, a.iso
        a.close()
    print('gui_new_day ok')


if __name__ == '__main__':
    main()
