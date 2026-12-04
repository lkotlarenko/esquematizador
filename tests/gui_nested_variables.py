"""Her variables inside her variables, in the template editor: the preview and "Sortear outro
exemplo" fill them in, a circle shows blank (never hangs), and nothing is marked as a typo."""

import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.documents.templates import TemplateLibrary, default_template
from receitas.documents.variables import VariableLibrary
from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        VariableLibrary(home).save(
            [
                {'name': 'intro', 'options': ['Olá! {saudacao} Hoje tem {receita}.'], 'mode': 'bag'},
                {'name': 'saudacao', 'options': ['Bom dia!', 'Boa tarde!'], 'mode': 'bag'},
                {'name': 'a', 'options': ['A{b}'], 'mode': 'bag'},
                {'name': 'b', 'options': ['B{a}'], 'mode': 'bag'},
            ]
        )
        data = default_template()
        data['name'] = 'Aninhado'
        data['sections'][0]['text'] = '{intro}\nCirculo: {a}\n' + data['sections'][0]['text']
        TemplateLibrary(home).save(data)
        root = tk.Tk()
        a = App(root, home)
        a.set_active_template('Aninhado')
        root.update()
        e = a.template_editor()
        root.update()
        seen = set()
        started = time.monotonic()
        for _ in range(10):
            e.reshuffle()
            first, second = e.preview.plain_text().split('\n')[:2]
            assert first.startswith(('Olá! Bom dia! Hoje tem', 'Olá! Boa tarde! Hoje tem')), first
            assert '{' not in first, first
            seen.add(first.split('!')[1])
            assert second == 'Circulo: AB', second  # back at {a}: blank there
        assert time.monotonic() - started < 10
        assert len(seen) > 1, 'Sortear outro exemplo draws the inner variable too'
        assert not e.section_text.tag_ranges('unknown')
        assert not any('não é uma das suas variáveis' in n for n in e.notes()), e.notes()
        e.window.destroy()
        a.close()
    print('gui_nested_variables ok')


if __name__ == '__main__':
    main()
