"""Template editor comforts: the save badge (Salvando… → Alterações salvas ✓), renaming a part in
the list (double-click too; the document never changes), and a window that can be maximised and
opens again at the size she left it."""

import json
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.documents.template import SAMPLE_RECIPE, render_text
from receitas.ui.app import App


def settle(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        root = tk.Tk()
        a = App(root, home)
        settle(root)
        e = a.template_editor()
        settle(root)
        assert not e.save_badge.winfo_manager(), 'the built-in model never changes: no badge'
        e.new_from_starter('simples')
        settle(root)
        assert e.save_badge.winfo_manager() and e.save_text.get() == 'Alterações salvas ✓'

        # Typing: "Salvando…" at once, "Alterações salvas ✓" once it is on disk.
        e.section_text.insert('end', ' mais')
        e.section_text.edit_modified(True)
        e.text_changed()
        assert e.save_text.get() == 'Salvando…', e.save_text.get()
        assert str(e.save_badge.cget('style')) == 'Window.Queued.TFrame'
        settle(root, 0.9)
        assert e.save_text.get() == 'Alterações salvas ✓', e.save_text.get()
        assert str(e.save_badge.cget('style')) == 'Window.Ready.TFrame'
        saved = e.library.get(e.name)
        assert saved['sections'][0]['text'].endswith(' mais')

        # Renaming a part: by the button or a double-click; only the list changes, never Word.
        before = render_text(SAMPLE_RECIPE, saved, '2026-05-10', author='Pessoa Exemplo')
        e.section_list.selection_set(1)
        e.section_clicked()
        with patch.object(e, 'ask_name', return_value='Minha lista de compras') as asked:
            e.section_list.event_generate('<<RowActivate>>')
            settle(root, 0.9)
        assert asked.called
        assert e.section_list.items[1].startswith('2. Minha lista de compras'), e.section_list.items
        reloaded = e.library.get(e.name)
        assert reloaded['sections'][1]['title'] == 'Minha lista de compras'
        assert render_text(SAMPLE_RECIPE, reloaded, '2026-05-10', author='Pessoa Exemplo') == before
        with patch.object(e, 'ask_name', return_value=''):  # empty: back to the automatic name
            e.rename_part_button.invoke()
            settle(root, 0.9)
        assert 'title' not in e.library.get(e.name)['sections'][1]

        # The window: resizable, not "transient" (Windows would hide the maximise button), and it
        # opens again at the size she left it.
        assert e.window.resizable() == (True, True)
        assert not e.window.transient()
        e.window.geometry('900x620+60+40')
        settle(root)
        e.close()
        settle(root)
        remembered = a.settings['template_editor_geometry']
        assert remembered.startswith('900x620'), remembered
        config = json.loads((home / 'config.json').read_text(encoding='utf-8'))
        assert config['settings']['template_editor_geometry'] == remembered
        e2 = a.template_editor()
        settle(root)
        assert abs(e2.window.winfo_width() - 900) <= 30, e2.window.winfo_width()
        e2.close()
        settle(root)
        # Maximised is remembered as such.
        a.settings['template_editor_geometry'] = 'zoomed'
        with patch('receitas.ui.templates.layout.window_size.apply') as apply:
            e3 = a.template_editor()
            settle(root)
        assert apply.call_args[0][1] == 'zoomed'
        e3.close()
        a.close()
    print('gui_template_comforts ok')


if __name__ == '__main__':
    main()
