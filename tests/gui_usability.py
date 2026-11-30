"""Offline tests for daily navigation, clipboard and embedded icon."""

import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from receitas.storage.files import day_name
from receitas.ui.app import App


def main():
    with TemporaryDirectory() as d:
        root = tk.Tk()
        app = App(root, Path(d))
        root.update()
        assert app.app_icon.width() == 256
        assert app.menu.entrycget(app.menu_actions['copy'], 'state') == 'disabled'
        app.input.insert('1.0', 'https://youtu.be/Abc123xyz_0 (Bolo)')
        root.clipboard_clear()
        root.clipboard_append('https://youtu.be/Def456uvw-1 (Molho)')
        app.paste()
        assert app.input.get('1.0', 'end-1c').count('youtu.be') == 2
        app.add()
        root.update()
        assert len(app.rows) == 2
        today = app.iso
        r = app.rows[0]
        r.update(ingredients='2 ovos', status='review', extraction_status='review', channel='Canal')
        app.persist()
        app.load_editor(r['id'])
        app.copy_ingredients()
        assert root.clipboard_get() == 'CONFERIR LISTA:\n2 ovos'
        r.update(approved=True)
        app.load_editor(r['id'])
        app.copy_ingredients()
        assert root.clipboard_get() == '2 ovos'
        old = (date.today() - timedelta(days=1)).isoformat()
        app.dayvar.set(day_name(old))
        app.change_day()
        assert app.iso == old and not app.rows
        app.input.insert('1.0', 'https://youtu.be/abcdefghijk (Ontem)')
        app.add()
        root.update()
        assert day_name(old) in app.historybox['values'] and day_name(today) in app.historybox['values']
        app.today()
        root.update()
        assert app.iso == today and len(app.rows) == 2
        app.historyvar.set(day_name(old))
        app.pick_history()
        root.update()
        assert app.iso == old and len(app.rows) == 1
        app.editor_dirty = True
        with patch('receitas.ui.app.messagebox.askyesnocancel', return_value=None):
            app.today()
        assert app.iso == old and app.dayvar.get() == day_name(old)
        app.editor_dirty = False
        app.close()
        print(
            'Usability GUI: embedded icon, append clipboard, warning copy, daily history, today and cancel navigation OK'
        )


if __name__ == '__main__':
    main()
