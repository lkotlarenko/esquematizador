"""Offline tests for daily navigation, clipboard and embedded icon."""

import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from receitas.ui.app import App
from receitas.ui.layout import friendly_date
from tests.helpers import descendants


def main():
    with TemporaryDirectory() as d:
        root = tk.Tk()
        app = App(root, Path(d))
        root.update()
        assert app.window_icons[0].width() == 256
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
        app.change_day(old)
        root.update()
        assert app.iso == old and not app.rows
        assert app.header_title.cget('text') == 'Receitas do dia' and app.todaybtn.winfo_ismapped()
        assert app.dayvar.get() == friendly_date(old)
        app.input.insert('1.0', 'https://youtu.be/abcdefghijk (Ontem)')
        app.add()
        root.update()
        assert (Path(d) / 'days' / f'{old}.json').exists() and (Path(d) / 'days' / f'{today}.json').exists()
        app.calendar_window()
        root.update()
        days = [w for w in descendants(app.calendar_dialog) if isinstance(w, tk.ttk.Button)]
        assert any(w.cget('style') == 'Primary.TButton' for w in days), 'the chosen day is highlighted'
        app.calendar_dialog.destroy()
        app.today()
        root.update()
        assert app.iso == today and len(app.rows) == 2 and not app.todaybtn.winfo_ismapped()
        assert app.header_title.cget('text') == 'Receitas de hoje'
        app.change_day(old)
        root.update()
        assert app.iso == old and len(app.rows) == 1
        app.recipes.selection_set(app.rows[0]['id'])
        app.editor_dirty = True
        with patch('receitas.ui.feedback.choose', return_value=None):
            app.today()
        assert app.iso == old and app.dayvar.get() == friendly_date(old), 'cancel keeps the day'
        app.editor_dirty = False
        app.close()
        print(
            'Usability GUI: embedded icon, append clipboard, warning copy, daily history, today and cancel navigation OK'
        )


if __name__ == '__main__':
    main()
