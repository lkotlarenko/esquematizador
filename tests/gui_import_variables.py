"""A received template whose variables share a name with hers: she chooses, nothing is lost.

"Ficar com as minhas" keeps her words; "Usar as do modelo" takes the template's. The dialog is
answered by the test (never left waiting on screen)."""

import json
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.documents.variables import VariableLibrary
from receitas.ui.app import App


def settle(root):
    for _ in range(3):
        root.update_idletasks()
        root.update()


def shared_file(folder: Path, name: str) -> Path:
    data = {
        'name': name,
        'sections': [
            {'kind': 'paragraph', 'text': '{intro} {titulo}'},
            {'kind': 'ingredients', 'text': '{ingredientes}'},
            {'kind': 'preparation', 'text': '{preparo}'},
        ],
        'variaveis': [{'name': 'intro', 'options': ['Do modelo!'], 'mode': 'bag'}],
    }
    path = folder / f'{name}.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def options(home: Path) -> list[str]:
    return next(v['options'] for v in VariableLibrary(home).load() if v['name'] == 'intro')


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        VariableLibrary(home).save([{'name': 'intro', 'options': ['Minhas palavras'], 'mode': 'bag'}])
        root = tk.Tk()
        a = App(root, home)
        settle(root)
        e = a.template_editor()
        settle(root)

        asked = []
        with patch.object(type(e), 'ask_variables', lambda self, c: asked.append(c) or False):
            e.import_template(str(shared_file(home, 'Recebido um')))
        settle(root)
        assert asked and [v['name'] for v in asked[0]] == ['intro'], e.status.get()
        assert options(home) == ['Minhas palavras']  # hers stay
        assert 'Recebido um' in e.names

        with patch.object(type(e), 'ask_variables', lambda self, c: True):
            e.import_template(str(shared_file(home, 'Recebido dois')))
        settle(root)
        assert options(home) == ['Do modelo!']  # she chose the template's words
        assert any(b.cget('text') == '{intro}' for b in e.wildcard_chips)

        e.close()
        root.destroy()
    print('gui_import_variables ok')


if __name__ == '__main__':
    main()
