"""Configurações → Inteligência artificial: "Tirar medidas da lista de ingredientes em linha",
on by default; the Modelos preview follows it at once."""

import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.ui.app import App
from receitas.ui.settings.window import TABS


def pump(root, seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        a.settings['template_tutorial_seen'] = True
        pump(root)
        a.settings_window('ai')
        pump(root)
        vals = a.settings_form_vals
        switch = vals['inline_without_quantities']
        assert switch.get() is True, 'on by default'
        assert switch.widget.label.cget('text') == 'Tirar medidas da lista de ingredientes em linha'
        a.settings_tabs.select([k for k, _ in TABS].index('ai'))
        a.settings_dialog.destroy()
        pump(root)

        e = a.template_editor()
        pump(root)
        text = e.preview.text.get('1.0', 'end')
        assert 'cenouras, ovos, óleo, açúcar, farinha de trigo, fermento em pó' in text, text[:400]
        assert '3 cenouras médias' in text  # the normal list keeps its measures
        a.settings['inline_without_quantities'] = False
        e.refresh_preview()
        pump(root)
        text = e.preview.text.get('1.0', 'end')
        assert '3 cenouras médias, 3 ovos, 1 xícara de óleo' in text, text[:400]
        e.close()
        root.destroy()
    print('gui_inline_names ok')


if __name__ == '__main__':
    main()
