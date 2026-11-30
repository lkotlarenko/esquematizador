"""The AI notice ("nunca inventa nem escreve receitas") is where she looks for it."""

import tempfile
import tkinter as tk
from pathlib import Path

from receitas.texts import AI_NOTICE
from receitas.ui.app import App
from receitas.ui.dialogs import GUIDE
from tests.gui_drive import labels


def main():
    assert 'nunca inventa nem escreve receitas' in AI_NOTICE
    assert 'lê os vídeos e links que você colou' in AI_NOTICE
    assert any(AI_NOTICE in body for _, body in GUIDE)
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.update()
        a.settings_window('ai')
        root.update()
        assert AI_NOTICE in labels(a.settings_dialog)
        a.settings_dialog.destroy()
        a.about()
        root.update()
        about = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_exists()][-1]
        assert AI_NOTICE in labels(about)
        about.destroy()
        a.close()
    readme = (Path(__file__).resolve().parent.parent / 'README.md').read_text(encoding='utf-8')
    assert 'nunca inventa nem escreve receitas' in readme
    print('AI notice: Settings, About, guide and README OK')


if __name__ == '__main__':
    main()
