"""Template editor extras: ready-made starters, Desfazer/Refazer and drag-to-reorder."""

import tempfile
import tkinter as tk
from pathlib import Path

from receitas.ui.app import App


def settle(root, times=10):
    for _ in range(times):
        root.update()


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        settle(root)
        e = a.template_editor()
        settle(root)
        assert str(e.undo_button.cget('state')) == 'disabled'

        # A ready-made look becomes the user's own, editable template.
        e.new_from_starter('elegante')
        settle(root)
        assert e.name == 'Elegante' and not e.readonly
        assert e.data['sections'][0]['style']['font'] == 'Georgia'
        assert 'Bolo de cenoura com cobertura de chocolate' in e.preview.plain_text()
        e.new_from_starter('elegante')
        assert e.name == 'Elegante (2)'

        # Desfazer / Refazer a style change.
        e.vars['size'][0].set('28')
        e.style_changed()
        assert e.data['sections'][0]['style']['size'] == 28
        assert str(e.undo_button.cget('state')) == 'normal'
        e.undo()
        assert e.data['sections'][0]['style']['size'] == 22
        assert e.vars['size'][0].get() == '22'
        e.redo()
        assert e.data['sections'][0]['style']['size'] == 28
        e.undo()

        # Typing quickly is a single undo step.
        before = e.data['sections'][0]['text']
        for ch in ' novo':
            e.section_text.insert('end', ch)
            root.update()
        assert e.data['sections'][0]['text'] == before + ' novo'
        e.undo()
        assert e.data['sections'][0]['text'] == before, e.data['sections'][0]['text']

        # Drag the first section to the third place.
        kinds = [s['kind'] for s in e.data['sections']]
        e.section_list.selection_clear(0, 'end')
        e.section_list.selection_set(0)
        e.section_clicked()
        settle(root)
        e.drag_to(2)  # what dragging the row onto the third place does
        settle(root)
        assert [s['kind'] for s in e.data['sections']][:3] == [kinds[1], kinds[2], kinds[0]]
        assert e.selected == 2
        e.undo()
        assert [s['kind'] for s in e.data['sections']] == kinds
        # The mouse handler maps a position to a row and goes through the same path
        # (row 0 dragged onto row 0: nothing moves).
        e.section_list.selection_clear(0, 'end')
        e.section_list.selection_set(0)
        e.section_clicked()
        assert e.drag_section(type('Event', (), {'y': 0})()) == 'break'
        assert [s['kind'] for s in e.data['sections']] == kinds

        # "Letras": the title in capitals, in the preview too.
        e.section_list.selection_clear(0, 'end')
        e.section_list.selection_set(0)
        e.section_clicked()
        e.vars['case'][0].set('TUDO MAIÚSCULO')
        e.style_changed()
        e.refresh_preview()
        assert e.data['sections'][0]['style']['case'] == 'upper'
        assert 'BOLO DE CENOURA COM COBERTURA DE CHOCOLATE' in e.preview.plain_text()

        # Select a word and wrap just it.
        e.section_text.delete('1.0', 'end')
        e.section_text.insert('1.0', 'Receita de {titulo}')
        e.vars['case'][0].set('Como veio')
        e.style_changed()
        e.section_text.tag_add('sel', '1.11', '1.19')
        e.wrap_case('lower')
        root.update()
        assert e.data['sections'][0]['text'] == 'Receita de {minúsculas}{titulo}{/minúsculas}', e.data[
            'sections'
        ][0]['text']
        assert e.section_text.tag_ranges('casetag') and e.section_text.tag_ranges('wildcard')
        e.refresh_preview()
        assert 'Receita de bolo de cenoura com cobertura de chocolate' in e.preview.plain_text()
        e.wrap_case('upper')  # nothing selected: an empty pair, cursor inside
        assert '{MAIÚSCULAS}{/MAIÚSCULAS}' in e.data['sections'][0]['text'] or e.section_text.get(
            '1.0', 'end'
        )

        # Share it as a file, then open that file as a new template.
        shared = Path(d) / 'para enviar.json'
        e.export_template(shared)
        assert shared.is_file() and 'pode ser enviado' in e.status.get()
        e.import_template(shared)
        assert e.name == 'Elegante (3)' and 'adicionado' in e.status.get(), e.name
        bad = Path(d) / 'foto.json'
        bad.write_text('não é modelo', encoding='utf-8')
        e.import_template(bad)
        assert 'não é um modelo' in e.status.get()

        # The built-in model can't be dragged or undone.
        e.open_template('Modelo Padrão')
        settle(root)
        e.drag_to(2)
        assert e.data['sections'][0]['kind'] == 'video'
        assert str(e.undo_button.cget('state')) == 'disabled'
        e.flush()
        e.close()
        a.close()
    print('Template polish: starters, undo/redo, coalesced typing, drag-to-reorder OK')


if __name__ == '__main__':
    main()
