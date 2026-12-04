"""Minhas variáveis in the template editor: create one, use its chip, see it in the preview,
draw another example, rename it (templates follow) and delete it (its line is left out)."""

import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.documents.variables import VariableLibrary
from receitas.ui.app import App
from receitas.ui.templates.variables import VariablesWindow


def settle(root):
    for _ in range(3):
        root.update_idletasks()
        root.update()


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        # The Modelo Padrão brings a variable of its own; this test starts from none at all.
        quiet = patch('receitas.documents.templates.library.TemplateLibrary.adopt', return_value=[])
        quiet.start()
        root = tk.Tk()
        a = App(root, home)
        settle(root)
        e = a.template_editor()
        settle(root)
        standard = e.standard_chips
        assert e.wildcard_chips[-1].cget('text') == 'Minhas variáveis…'
        assert not e.shuffle_button.winfo_manager()  # nothing to draw yet
        e.new_from_starter('simples')
        settle(root)
        assert not e.readonly

        # Create {intro} with three options in the window.
        w = VariablesWindow(a, e.window, on_change=e.variables_changed, on_rename=e.variable_renamed)
        settle(root)
        assert 'Nenhuma variável' in w.name_text.get()
        with patch.object(w, 'ask_name', return_value='intro'):
            w.new()
        # One row per option: write in the first, add two more with "+ Adicionar opção".
        assert len(w.option_entries) == 1 and w.option_vars[0].get() == ''
        w.option_vars[0].set('Oi, gente!')
        w.add_button.invoke()
        w.option_vars[1].set('Olá, pessoal!')
        w.add_option('Bem-vindos!')
        w.add_option('Para tirar')
        w.remove_option(3)  # "Tirar" takes a row out
        assert w.options_now() == ['Oi, gente!', 'Olá, pessoal!', 'Bem-vindos!']
        w.mode.set('bag')
        assert w.dirty()
        w.save()
        settle(root)
        assert not w.dirty()
        assert VariableLibrary(home).load()[0]['options'] == ['Oi, gente!', 'Olá, pessoal!', 'Bem-vindos!']
        assert [b.cget('text') for b in e.wildcard_chips[standard:]] == ['{intro}', 'Minhas variáveis…']
        assert e.shuffle_button.winfo_manager()

        # Use the chip in the first part; the preview shows one of the options.
        e.section_list.selection_set(0)
        e.section_clicked()
        settle(root)
        e.section_text.mark_set('insert', '1.0')
        e.wildcard_chips[standard].invoke()
        settle(root)
        e.flush()
        e.refresh_preview()
        assert e.data['sections'][0]['text'].startswith('{intro}')
        options = ('Oi, gente!', 'Olá, pessoal!', 'Bem-vindos!')
        seen = set()
        for _ in range(12):
            e.reshuffle()
            first = e.preview.plain_text().split('\n')[0]
            assert first.startswith(options), first
            seen.add(next(o for o in options if first.startswith(o)))
        assert len(seen) > 1  # "Sortear outro exemplo" really draws again
        assert VariableLibrary(home)._state() == {}  # previews never move the choice forward

        # Rename: the template follows, on disk and in the open editor. (3.12 left the old name in
        # the editor, and the next keystroke saved it back: its line then vanished from documents.)
        with patch.object(w, 'ask_name', return_value='saudacao'):
            w.rename()
        settle(root)
        assert e.library.get(e.name)['sections'][0]['text'].startswith('{saudacao}')
        assert e.section_text.get('1.0', '1.end').startswith('{saudacao}'), e.section_text.get('1.0', '1.end')
        e.section_text.insert('end', ' ')
        e.section_text.edit_modified(True)
        e.text_changed()
        e.flush()
        assert e.library.get(e.name)['sections'][0]['text'].startswith('{saudacao}')
        assert not any('{intro}' in n for n in e.notes()), e.notes()
        steps = [e.data, *e.history, *e.future]  # undo steps follow too
        assert not any('{intro}' in sec['text'] for data in steps for sec in data['sections'])
        e.open_template(e.name)
        settle(root)

        # Delete: asked first; the line with it is left out of documents and the editor says why.
        with patch('receitas.ui.templates.variables.feedback.ask', return_value=True):
            w.delete()
        settle(root)
        assert VariableLibrary(home).load() == []
        assert [b.cget('text') for b in e.wildcard_chips[standard:]] == ['Minhas variáveis…']
        e.refresh_preview()
        assert '{saudacao}' not in e.preview.plain_text()
        assert any('{saudacao}' in n for n in e.notes()), e.notes()
        w.window.destroy()
        a.close()
    print('gui_variables ok')


if __name__ == '__main__':
    main()
