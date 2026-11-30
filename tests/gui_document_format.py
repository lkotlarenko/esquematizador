"""Template manager and section editor, driven through the real windows (no network)."""

import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from docx import Document

from receitas.documents.templates import BUILTIN_NAME
from receitas.documents.writer import save_document
from receitas.domain.parsing import parse_email
from receitas.ui.app import App
from tests import QUESTIONS
from tests.gui_polish import descendants


def button(window, text):
    return next(x for x in descendants(window) if isinstance(x, ttk.Button) and x.cget('text') == text)


def label_texts(window):
    texts = []
    for x in descendants(window):
        if isinstance(x, ttk.Label):
            var = str(x.cget('textvariable'))
            texts.append(x.getvar(var) if var else str(x.cget('text')))
    return texts


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        from receitas.config.defaults import DEFAULTS
        from receitas.config.store import ConfigStore

        ConfigStore(home).save(dict(DEFAULTS, social_handle='@perfil_exemplo', author='Ana'), {})
        root = tk.Tk()
        a = App(root, home)
        a.no_open = True
        root.update()

        # Settings → Documentos shows the model in use and opens the editor.
        a.settings_window('documents')
        root.update()
        w = a.settings_dialog
        assert a.settings_tabs.tab(a.settings_tabs.select()) == 'Documentos'
        assert 'Em uso: Modelo Padrão' in label_texts(w)
        button(w, 'Abrir modelos…').invoke()
        root.update()
        e = a.template_window
        assert e.window.winfo_viewable()

        # The built-in model is read-only, and its preview already shows the sample recipe.
        assert e.name == BUILTIN_NAME and e.readonly
        assert str(e.section_text.cget('state')) == 'disabled'
        text = e.preview.plain_text()
        assert 'Bolo de cenoura com cobertura de chocolate' in text
        assert 'Receita escrita por Ana em' in text
        assert 'Gostou? Siga @perfil_exemplo' in text
        assert '•\t3 ovos' in text

        # Duplicate it, then edit a copy.
        button(e.window, 'Fazer uma cópia para mudar').invoke()
        root.update()
        assert e.name == 'Meu modelo' and not e.readonly
        assert (home / 'templates').is_dir()

        # Section 2 is the title: make it big, bold and centred, in Georgia.
        e.section_list.selection_clear(0, 'end')
        e.section_list.selection_set(1)
        e.section_clicked()
        root.update()
        assert e.data['sections'][1]['kind'] == 'title'
        e.vars['font'][0].set('Georgia')
        e.vars['size'][0].set('20')
        e.vars['align'][0].set('Centralizado')
        e.vars['color'][0].set('Vinho')
        e.vars['highlight'][0].set('Amarelo-claro')
        e.vars['bold'][0].set(True)
        e.style_changed()
        style = e.data['sections'][1]['style']
        assert (style['font'], style['size'], style['align'], style['bold']) == (
            'Georgia',
            20,
            'center',
            True,
        )
        assert (style['color'], style['highlight']) == ('7B2D26', 'FFF2CC')

        # A new free-text section with a wildcard chip, moved up one place.
        e.add('text')
        root.update()
        assert e.data['sections'][2]['kind'] == 'text'
        e.section_text.insert('end', 'Hoje: ')
        button(e.window, 'Nome da receita').invoke()
        root.update()
        assert e.data['sections'][2]['text'] == 'Hoje: {titulo}', e.data['sections'][2]['text']
        e.move(-1)
        assert e.data['sections'][1]['text'] == 'Hoje: {titulo}' and e.selected == 1
        root.after(700)
        for _ in range(20):
            root.update()
            root.after(60)
        e.flush()
        assert e.saved and 'guardado' in e.status.get(), e.status.get()
        root.update()
        assert 'Hoje: Bolo de cenoura com cobertura de chocolate' in e.preview.plain_text()

        # Removing the ingredient section asks first (the test answers "Manter").
        index = next(i for i, s in enumerate(e.data['sections']) if '{ingredientes}' in s['text'])
        e.section_list.selection_clear(0, 'end')
        e.section_list.selection_set(index)
        e.section_clicked()
        count = len(e.data['sections'])
        QUESTIONS.clear()
        e.remove()
        assert QUESTIONS == ['Remover a seção dos ingredientes?'] and len(e.data['sections']) == count

        # Typing away {ingredientes} is not saved, and the window says why.
        e.section_text.delete('1.0', 'end')
        e.section_text.insert('1.0', 'Ingredientes')
        root.update()
        e.flush()
        assert not e.saved and 'ingredientes' in e.status.get().lower()
        e.section_text.insert('end', '\n')
        button(e.window, 'Ingredientes').invoke()
        root.update()
        assert e.flush() and e.saved

        # "Ver no Word" writes a real sample document.
        button(e.window, 'Ver no Word').invoke()
        sample = Document(e.last_sample)
        title = next(p for p in sample.paragraphs if p.text == 'Bolo de cenoura com cobertura de chocolate')
        assert title.runs[0].font.name == 'Georgia' and title.runs[0].bold

        # Use it: settings remember it, and the Documentos tab says so.
        button(e.window, 'Usar este modelo').invoke()
        root.update()
        assert a.settings['active_template'] == 'Meu modelo'
        assert e.use_button.cget('text') == 'Em uso nos documentos ✓'
        e.close()
        root.update()
        assert not e.window.winfo_exists()
        assert w.winfo_exists()
        assert 'Em uso: Meu modelo' in label_texts(w)
        button(w, 'Salvar configurações').invoke()
        root.update()
        a.close()

        # After a restart the copy is still in use and documents follow it.
        root = tk.Tk()
        a = App(root, home)
        root.update()
        assert a.settings['active_template'] == 'Meu modelo'
        template = a.active_template()
        assert template['sections'][1]['text'] == 'Hoje: {titulo}'
        row = parse_email('https://youtu.be/abcdefghijk (EMPADÃO_DE_FRANGO)')[0][0]
        row.update(channel='Canal', ingredients='2 ovos\n1 xícara de farinha', approved=True)
        path = save_document(row, template, a.iso, home / 'docs', author='Ana', brand=a.settings)
        doc = Document(path)
        texts = [p.text for p in doc.paragraphs]
        assert 'Hoje: Empadão de frango' in texts
        heading = doc.paragraphs[texts.index('Empadão de frango')]
        assert heading.alignment == 1 and heading.runs[0].font.size.pt == 20

        # The recipe preview window uses the same template.
        a.rows = [row]
        a.refresh()
        a.select_row(row['id'])
        root.update()
        a.preview()
        root.update()
        shown = a.preview_page.plain_text()
        assert shown.startswith('https://www.youtube.com/watch?v=abcdefghijk')
        assert 'Hoje: Empadão de frango' in shown and '•\t2 ovos' in shown
        assert 'Modelo: Meu modelo' in label_texts(a.preview_page.frame.winfo_toplevel())
        a.close()
    print(
        'Templates: read-only default, duplicate, styles, chips, order, checks, Word sample, persistence OK'
    )


if __name__ == '__main__':
    main()
