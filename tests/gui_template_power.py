"""3.23 in the template editor and Minhas variáveis: the color squares (and "Outra cor…"), the thin
line after a part, "Duplicar parte", the new magic words as chips, and a variable's "Se ficar em
branco" text, "Duplicar" and "Testar". The Modelo Padrão never changes, and every new control
stays readable in light, dark and high contrast."""

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from docx import Document

from receitas.documents.template import SAMPLE_RECIPE, render, render_text
from receitas.documents.templates import COLORS, default_template
from receitas.documents.variables import VariableLibrary
from receitas.ui.app import App
from receitas.ui.templates.variables import VariablesWindow

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None


def settle(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def shot(window, name):
    if SHOTS is None:
        return
    from PIL import ImageGrab

    window.update()
    x, y, w, h = window.winfo_rootx(), window.winfo_rooty(), window.winfo_width(), window.winfo_height()
    ImageGrab.grab((x, y, x + w, y + h), xdisplay=window.winfo_screen()).save(SHOTS / f'{name}.png')


def check_template_editor(a, root, theme):
    before = render_text(SAMPLE_RECIPE, default_template(), '2026-12-20', author='Pessoa Exemplo')
    e = a.template_editor()
    settle(root)
    e.window.geometry('1180x760+0+0')
    settle(root)
    e.tabs.select(e.look_page)
    settle(root)
    swatches = e.swatches
    assert not swatches.enabled, 'Modelo Padrão: the squares are shown but change nothing'
    with patch.object(e, 'ask_name', return_value=f'Meu modelo {theme}'):
        e.duplicate()
    settle(root, 0.6)
    assert not e.readonly and swatches.enabled
    # The squares: every color of the list, in rows that fit, none cut off.
    assert len(swatches.squares) == len(COLORS)
    right = max(b.winfo_rootx() + b.winfo_width() for b, _ in swatches.squares)
    assert right <= e.look_page.winfo_rootx() + e.look_page.winfo_width(), 'a square is cut off'
    # Clicking "Vinho" picks it (name shown, saved, preview in that color).
    e.section_list.selection_set(1)
    e.section_clicked()
    settle(root)
    vinho = next(b for b, v in swatches.squares if v == '7B2D26')
    vinho.event_generate('<Button-1>')
    settle(root, 0.8)
    assert swatches.name.get() == 'Vinho', swatches.name.get()
    assert e.data['sections'][1]['style']['color'] == '7B2D26'
    assert e.library.get(e.name)['sections'][1]['style']['color'] == '7B2D26'
    tags = [t for t in e.preview.text.tag_names() if e.preview.text.tag_cget(t, 'foreground') == '#7B2D26']
    assert tags, 'the preview shows the color'
    shot(e.window, f'editor-swatches-{theme}')
    # "Outra cor…": any exact color, shown as its own square; a pale one is gently pointed out.
    with patch.object(swatches, 'ask', return_value='F2E205'):
        swatches.other.invoke()
    settle(root, 0.8)
    assert e.data['sections'][1]['style']['color'] == 'F2E205'
    assert swatches.custom.winfo_manager() == 'grid' and swatches.name.get() == 'Sua cor'
    assert swatches.warning_label.winfo_manager(), 'a pale color is pointed out'
    with patch.object(swatches, 'ask', return_value='14532D'):
        swatches.other.invoke()
    settle(root, 0.8)
    assert not swatches.warning_label.winfo_manager()
    # The thin line after a part, in the preview and in Word.
    divider = e.look_vars['divider'][0]
    divider.set(True)
    e.style_changed()
    settle(root, 0.8)
    assert e.data['sections'][1]['style'].get('divider') is True
    assert e.preview.rules, 'the preview draws the line'
    if not e.preview.text.winfo_ismapped():  # a smaller screen: the preview has its own tab
        e.tabs.select(e.preview_tab)
        settle(root, 0.5)
    assert e.preview.rules[0].winfo_width() > 100, e.preview.rules[0].winfo_width()
    e.tabs.select(e.look_page)
    settle(root, 0.3)
    divider.set(False)
    e.style_changed()
    settle(root, 0.8)
    assert 'divider' not in e.data['sections'][1]['style'], 'off: the template stays as before'
    divider.set(True)
    e.style_changed()
    settle(root, 0.8)
    shot(e.window, f'editor-custom-{theme}')
    # Duplicar parte: right below, same look; never the part with the list.
    count = len(e.data['sections'])
    e.copy_part_button.invoke()
    settle(root, 0.8)
    assert len(e.data['sections']) == count + 1 and e.selected == 2
    assert e.data['sections'][2]['style'] == e.data['sections'][1]['style']
    listed = next(i for i, s in enumerate(e.data['sections']) if '{ingredientes}' in s['text'])
    e.section_list.selection_set(listed)
    e.section_clicked()
    settle(root)
    assert str(e.copy_part_button.cget('state')) == 'disabled'
    # The new words are chips in the Texto tab.
    e.tabs.select(e.text_page)
    settle(root)
    labels = [str(b.cget('text')) for b in e.wildcard_chips]
    for label in ('Dia da semana', 'Mês', 'Ano', 'Quantos ingredientes'):
        assert label in labels, labels
    # The Word file has the color and the line.
    saved = e.library.get(e.name)
    paragraphs = render(SAMPLE_RECIPE, saved, '2026-12-20', author='Pessoa Exemplo')
    assert any(p.role == 'divider' for p in paragraphs)
    from receitas.documents.writer import build_document

    doc = build_document(paragraphs)
    xml = doc.element.xml
    assert 'w:pBdr' in xml and '14532D' in xml, 'the line and the exact color reach Word'
    target = Path(a.home) / f'cores-{theme}.docx'
    doc.save(target)
    assert Document(target).paragraphs
    e.close()
    settle(root)
    after = render_text(SAMPLE_RECIPE, default_template(), '2026-12-20', author='Pessoa Exemplo')
    assert before == after, 'Modelo Padrão never changes'


def check_variables(a, root, theme):
    lib = VariableLibrary(a.home)
    lib.save([{'name': 'saudacao', 'options': ['Siga {perfil}!', 'Oi, gente!'], 'mode': 'order'}])
    win = VariablesWindow(a, root)
    settle(root, 0.5)
    win.window.geometry('1120x800+0+0')
    settle(root, 0.5)
    assert win.list.items[0] == '{saudacao}  ·  2 opções', win.list.items
    words = [str(c.cget('text')) for c in win.chips]
    for word in ('{dia_semana}', '{mes}', '{ano}', '{total_ingredientes}'):
        assert word in words, words
    # "Se ficar em branco": without a profile, "Siga {perfil}!" would leave the line out.
    a.settings['social_handle'] = ''
    win.fallback.set('Bom apetite!')
    win.save()
    settle(root)
    assert lib.load()[0]['fallback'] == 'Bom apetite!'
    win.focus_option(0)
    settle(root)
    assert win.example.get() == 'Bom apetite!', win.example.get()
    # Testar: the next three recipes, in order.
    win.test()
    settle(root)
    lines = win.example.get().splitlines()
    assert len(lines) == 3 and lines[0].startswith('1ª receita: '), lines
    assert 'Oi, gente!' in lines[1], lines
    shot(win.window, f'variables-{theme}')
    # Duplicar: a copy right below, with the same options and fallback.
    win.copy_button.invoke()
    settle(root)
    names = [v['name'] for v in lib.load()]
    assert names == ['saudacao', 'saudacao_copia'], names
    assert lib.load()[1]['fallback'] == 'Bom apetite!'
    win.window.destroy()
    settle(root)


def main():
    for theme, contrast in (('light', False), ('dark', False), ('light', True)):
        with tempfile.TemporaryDirectory() as d:
            root = tk.Tk()
            a = App(root, Path(d))
            a.settings.update(theme=theme, high_contrast=contrast, author='Pessoa Exemplo')
            a.style()
            settle(root)
            name = theme + ('-contraste' if contrast else '')
            check_template_editor(a, root, name)
            check_variables(a, root, name)
            a.close()
            try:
                root.destroy()
            except tk.TclError:
                pass
    print('gui_template_power ok')


if __name__ == '__main__':
    main()
