"""Configurações → Google Drive: detected folder, one click to use it, Testar envio."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App
from tests.gui_polish import descendants


def labels(window):
    out = []
    for x in descendants(window):
        if isinstance(x, tk.ttk.Label):
            var = str(x.cget('textvariable'))
            out.append(x.getvar(var) if var else str(x.cget('text')))
    return out


def button(window, text):
    return next(x for x in descendants(window) if isinstance(x, tk.ttk.Button) and x.cget('text') == text)


def main():
    with tempfile.TemporaryDirectory() as d:
        drive_root = Path(d) / 'G' / 'Meu Drive'
        drive_root.mkdir(parents=True)
        root = tk.Tk()
        a = App(root, Path(d) / 'dados')
        with patch('receitas.ui.settings_window.detect_sync_folders', return_value=[drive_root]):
            a.settings_window('drive')
        root.update()
        w = a.settings_dialog
        assert any(f'Encontrei o seu Google Drive em {drive_root}' in t for t in labels(w)), labels(w)
        button(w, 'Usar esta pasta').invoke()
        root.update()
        assert any('Pronto para usar: Meu Drive › Receitas' in t for t in labels(w)), labels(w)
        test_button = button(w, 'Testar envio')
        test_button.invoke()
        # Runs in the background; a second click while it runs does nothing.
        assert str(test_button.cget('state')) == 'disabled'
        test_button.invoke()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not any('Tudo certo ✓' in t for t in labels(w)):
            root.update()
            time.sleep(0.02)
        assert any('Tudo certo ✓' in t and 'Meu Drive › Receitas' in t for t in labels(w)), labels(w)
        assert str(test_button.cget('state')) == 'normal'
        assert (drive_root / 'Receitas').is_dir() and not list((drive_root / 'Receitas').iterdir())
        button(w, 'Salvar configurações').invoke()
        root.update()
        assert a.settings['drive_mode'] == 'sync'
        # "Abrir pasta das receitas": Drive on the web, with the synced folder one click away.
        opened = []
        with (
            patch('receitas.ui.app.webbrowser.open', side_effect=lambda url: opened.append(url) or True),
            patch('receitas.ui.app.open_path', side_effect=lambda p: opened.append(str(p))),
        ):
            assert a.open_recipes_folder() == 'web'
            assert opened == ['https://drive.google.com/drive/search?q=title%3A%22Receitas%22'], opened
            a.toaster.active[-1]['action']()  # "Abrir no computador"
            assert opened[-1] == str(drive_root / 'Receitas'), opened
            a.settings['drive_mode'] = 'off'
            assert a.open_recipes_folder() == 'local'
            assert opened[-1].endswith(a.iso[8:10] + '-' + a.iso[5:7] + '-' + a.iso[2:4]), opened
        assert a.settings['sync_path'] == str(drive_root / 'Receitas')
        a.close()
    print('Drive settings: detected folder, one-click use, Testar envio, saved OK')


if __name__ == '__main__':
    main()
