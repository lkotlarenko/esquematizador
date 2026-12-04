"""Configurações → Google Drive: with "Envio direto" chosen, the box says documents go straight to
her Google Drive online (never the Drive folder of this computer, even when it is installed)."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from receitas.ui.app import App
from receitas.ui.settings.window import TABS
from tests.helpers import descendants


def settle(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def status_text(page):
    return ' '.join(
        str(x.cget('text'))
        for x in descendants(page)
        if isinstance(x, ttk.Label) and str(x.cget('style')) == 'Inset.TLabel'
    )


def main():
    with tempfile.TemporaryDirectory() as d:
        installed = Path(d) / 'G' / 'Meu Drive'
        installed.mkdir(parents=True)
        root = tk.Tk()
        a = App(root, Path(d) / 'casa')
        a.settings.update(output=str(installed / 'Receitas'), sync_path='')
        settle(root)
        with patch('receitas.ui.settings.tabs_connections.detect_sync_folders', return_value=[installed]):
            a.settings_window('drive')
            settle(root)
        page = a.settings_tabs.pages[[k for k, _ in TABS].index('drive')]
        a.settings_tabs.select([k for k, _ in TABS].index('drive'))
        settle(root)
        mode = next(v for k, v in vars_of(a).items() if k == 'drive_mode')
        mode.set('sync')
        settle(root)
        assert 'Encontrei o seu Google Drive' in status_text(page), status_text(page)
        mode.set('api')
        settle(root)
        text = status_text(page)
        assert 'Envio direto' in text and 'direto para a sua conta do Google Drive' in text, text
        assert 'não é usada' in text and 'Encontrei' not in text, text
        assert 'Meu Drive' not in text.split('ficam em')[-1], 'the copies on this computer stay outside Drive'
        mode.set('off')
        settle(root)
        assert 'Encontrei o seu Google Drive' in status_text(page)  # off: the installed Drive is suggested
        a.settings_dialog.destroy()
        a.close()
    print('gui_drive_direct ok')


def vars_of(app):
    """The settings window's variables (kept on its Save button's closure)."""
    return app.settings_form_vals


if __name__ == '__main__':
    main()
