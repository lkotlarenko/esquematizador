"""Recipes seen on other days: one question for all the ones already made (take them off or make
them again), a recipe still waiting elsewhere brought to today with what was found, the preview
showing the words the document really got, and the editor marking a name that isn't a variable."""

import json
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.documents.templates import TemplateLibrary, default_template
from receitas.documents.variables import VariableLibrary
from receitas.ui.app import App
from receitas.ui.review import preview_values


def day(home, iso, rows):
    folder = home / 'days'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{iso}.json').write_text(json.dumps(rows), encoding='utf-8')


def pump(root, until, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        day(
            home,
            '2026-01-02',
            [
                {'id': 'aaaaaaaaaaa', 'name': 'Bolo', 'status': 'saved', 'file': str(home / 'Bolo.docx')},
                {'id': 'ddddddddddd', 'name': 'Pão', 'status': 'saved', 'file': str(home / 'Pao.docx')},
            ],
        )
        day(
            home,
            '2026-01-03',
            [{'id': 'bbbbbbbbbbb', 'name': 'Torta', 'status': 'review', 'ingredients': '2 ovos'}],
        )
        root = tk.Tk()
        a = App(root, home)
        root.update()
        toasts = []
        original = a.toast
        a.toast = lambda text, *args, **kw: (toasts.append((text, kw)), original(text, *args, **kw))
        links = '\n'.join(f'https://youtu.be/{v * 11}' for v in 'adbc')
        a.input.insert('1.0', links)
        assert a.add()
        assert pump(root, lambda: sum(1 for r in a.rows if r.get('earlier')) == 3)
        kinds = {r['id'][0]: r['earlier'].get('kind') for r in a.rows if r.get('earlier')}
        assert kinds == {'a': 'made', 'd': 'made', 'b': 'waiting'}, kinds
        texts = [t for t, _ in toasts]
        assert any('já fez antes' in t for t in texts) and any('ainda sem documento' in t for t in texts), (
            texts
        )

        # The box adapts: a waiting recipe offers Trazer para hoje.
        a.recipes.selection_set('bbbbbbbbbbb')
        root.update()
        assert a.earlier_first.cget('text') == 'Trazer para hoje'
        a.earlier_first.invoke()
        root.update()
        b = a.get('bbbbbbbbbbb')
        assert b['ingredients'] == '2 ovos' and not b.get('earlier'), b  # came with what was found
        there = json.loads((home / 'days' / '2026-01-03.json').read_text(encoding='utf-8'))
        assert there == [], there  # and left that day
        text, kw = toasts[-1]
        assert 'Trouxe a receita' in text
        kw['action']()  # Desfazer
        root.update()
        there = json.loads((home / 'days' / '2026-01-03.json').read_text(encoding='utf-8'))
        assert [r['id'] for r in there] == ['bbbbbbbbbbb']
        assert a.get('bbbbbbbbbbb').get('earlier', {}).get('kind') == 'waiting'

        # One question for all the ones already made.
        a.recipes.selection_set('aaaaaaaaaaa')
        root.update()
        assert a.earlier_first.cget('text') == 'Abrir a de antes'
        assert len(a.repeated_rows()) == 2
        with patch('receitas.ui.earlier.feedback.choose', return_value='remove'):
            a.choose_repeats()
        root.update()
        assert sorted(r['id'][0] for r in a.rows) == ['b', 'c'], [r['id'] for r in a.rows]
        toasts[-1][1]['action']()  # Desfazer
        root.update()
        assert sorted(r['id'][0] for r in a.rows) == ['a', 'b', 'c', 'd']
        with patch('receitas.ui.earlier.feedback.choose', return_value='again'):
            a.choose_repeats()
        root.update()
        assert a.repeated_rows() == []

        # The preview: a made document shows its own words; otherwise an example, said so.
        VariableLibrary(home).save([{'name': 'intro', 'options': ['Oi!', 'Olá!'], 'mode': 'bag'}])
        data = default_template()
        data['name'] = 'Com intro'
        data['sections'][0]['text'] = '{intro}\n' + data['sections'][0]['text']
        TemplateLibrary(home).save(data)
        template = TemplateLibrary(home).get('Com intro')
        values, example = preview_values(VariableLibrary(home), {'file': ''}, template)
        assert example and values['{intro}'] in ('Oi!', 'Olá!')
        made = {'file': 'x.docx', 'variable_values': {'{intro}': 'Olá!'}}
        for _ in range(5):
            values, example = preview_values(VariableLibrary(home), made, template)
            assert values['{intro}'] == 'Olá!' and not example

        # The editor: her variable in the accent colour, a typo in amber with a hint.
        a.set_active_template('Com intro')
        e = a.template_editor()
        root.update()
        e.section_text.insert('1.0', '{intor} ')
        e.section_text.edit_modified(True)
        e.text_changed()
        root.update()
        assert e.section_text.tag_ranges('unknown'), 'a name that is not a variable is marked'
        marked = [str(i) for i in e.section_text.tag_ranges('wildcard')]
        assert marked, 'her variable is coloured like the built-in words'
        e.section_text.insert('1.0', '{minusculas}x{/minusculas} ')
        e.section_text.edit_modified(True)
        e.text_changed()
        root.update()
        notes = e.notes()
        assert any('{intor}' in n and 'Você quis dizer {intro}?' in n for n in notes), notes
        assert not any('{minusculas}' in n for n in notes), 'a case tag in small letters is not a typo'
        e.window.destroy()
        a.close()
    print('gui_repeats_waiting ok')


if __name__ == '__main__':
    main()
