"""Verify the visible document settings and persistence, without network calls."""

import tempfile
import tkinter as tk
from pathlib import Path

from receitas.domain.parsing import parse_email
from receitas.ui.app import App
from tests.gui_polish import descendants


def main():
    with tempfile.TemporaryDirectory() as d:
        a_home = Path(d)
        a_home.mkdir(exist_ok=True)
        from receitas.config.defaults import DEFAULTS
        from receitas.config.store import ConfigStore

        ConfigStore(a_home).save(dict(DEFAULTS, social_handle='@perfil_exemplo'), {})
        root = tk.Tk()
        a = App(root, Path(d))
        root.update()
        a.rows = parse_email('https://youtu.be/abcdefghijk (EMPADÃO_DE_FRANGO)')[0]
        a.refresh()
        assert a.tree.item('abcdefghijk', 'text').endswith('Empadão de frango')
        a.settings_window()
        root.update()
        w = a.settings_dialog
        tabs = next(x for x in descendants(w) if isinstance(x, tk.ttk.Notebook))
        tabs.select(1)
        root.update()
        assert tabs.tab(tabs.select(), 'text') == 'Documentos'
        checkbox = next(
            x
            for x in descendants(w)
            if isinstance(x, tk.ttk.Checkbutton) and 'Usar marcadores' in x.cget('text')
        )
        assert checkbox.winfo_viewable()
        checkbox.invoke()
        entries = [x for x in descendants(w) if isinstance(x, tk.ttk.Entry) and x.get() == '@perfil_exemplo']
        assert len(entries) == 1
        entries[0].delete(0, 'end')
        entries[0].insert(0, '@receitas_teste')
        root.update()
        assert any(
            isinstance(x, tk.ttk.Label) and 'Gostou? Siga @receitas_teste' in str(x.cget('text'))
            for x in descendants(w)
        )
        next(
            x
            for x in descendants(w)
            if isinstance(x, tk.ttk.Button) and x.cget('text') == 'Salvar configurações'
        ).invoke()
        root.update()
        assert not a.settings['ingredient_bullets']
        assert a.settings['social_handle'] == '@receitas_teste'
        a.close()
        root = tk.Tk()
        a = App(root, Path(d))
        root.update()
        assert not a.settings['ingredient_bullets'] and a.settings['social_handle'] == '@receitas_teste'
        a.close()
    print('Document settings: sentence case, real controls, live preview, persistence OK')


if __name__ == '__main__':
    main()
