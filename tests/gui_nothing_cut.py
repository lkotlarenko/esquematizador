"""3.24: no button, switch or one-line label is ever narrower or shorter than its own words.

Every screen she uses is walked at the largest text size on a small laptop screen, twice: at the
usual scale (1024×708) and at 150 % scale on a 1366×768 screen (the hardest case Windows allows).
The words are measured in the widget's own letters, so this holds whatever fonts the computer has.
Labels that wrap are left out (their lines end before the wrap width by design).
"""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

from receitas.documents.variables import MAX_NAME, VariableLibrary
from receitas.domain.parsing import parse_email
from receitas.ui.app import App
from receitas.ui.settings.window import TABS
from receitas.ui.templates.variables import VariablesWindow
from tests.helpers import descendants

SETUPS = (
    # (scale, window), always at the largest text size
    (1.0, '1024x708+0+0'),
    (1.5, '1366x728+0+0'),
)
CHECKED = ('TButton', 'TCheckbutton', 'TRadiobutton', 'TLabel')
# The longest name allowed (30 letters) and an option long enough to wrap.
EXAMPLE_VARIABLES = [
    {
        'name': 'frase_de_abertura_das_receitas',
        'mode': 'bag',
        'options': [
            'Hoje tem {receita}, uma daquelas que a casa inteira pede de novo.',
            'Bora de {receita}?',
        ],
    },
    {'name': 'despedida_carinhosa_do_dia_xxx', 'mode': 'random', 'options': ['Bom apetite!']},
]
SLACK = 2  # pixels: rounding between font metrics and the theme's own drawing


def settle(root, seconds=0.35):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def cut_widgets(top, where):
    """Every visible widget whose words need more room than it got."""
    style = ttk.Style(top)
    found = []
    for w in [top, *descendants(top)]:
        try:
            cls = w.winfo_class()
            if cls not in CHECKED or not w.winfo_ismapped():
                continue
            text = str(w.cget('text'))
            if not text.strip() or (cls == 'TButton' and str(w.cget('compound')) == 'image'):
                continue
            if cls == 'TLabel' and int(str(w.cget('wraplength') or 0)):
                continue
            own = str(w.cget('font')) if cls == 'TLabel' else ''
            letters = tkfont.Font(root=top, font=own or style.lookup(str(w.cget('style')) or cls, 'font'))
            lines = text.split('\n')
            need_w = max(letters.measure(line) for line in lines)
            image = str(w.cget('image') or '')
            if image and str(w.cget('compound')) in ('left', 'right'):
                need_w += int(w.tk.call('image', 'width', image.split()[0]))
            need_h = letters.metrics('linespace') * len(lines)
            short_w, short_h = need_w - w.winfo_width(), need_h - w.winfo_height()
            if short_w > SLACK or short_h > SLACK:
                found.append(f'{where}: {cls} {text[:40]!r} is short by {short_w}×{short_h} px')
        except tk.TclError:
            continue
    return found


def rows():
    text = '\n'.join(f'https://youtu.be/Abc123xyz_{i} (Receita {i})' for i in range(4))
    found = parse_email(text)[0]
    states = [
        dict(status='grounded', extraction_status='grounded', ingredients='3 ovos\n2 xícaras de farinha'),
        dict(status='review', extraction_status='review', issues=['partial'], ingredients='1 frango'),
        dict(status='review', issues=['no_list'], ingredients='', note='A descrição não tem a lista.'),
        dict(status='pending', ingredients=''),
    ]
    for r, name, state in zip(found, ('Bolo', 'Torta', 'Pudim de leite', 'Pão'), states, strict=True):
        r.update(name=name, channel='Canal Exemplo', **state)
    return found


def check_variables(root, variables, where):
    """Nothing cut, the options have room to be written, and the rest is reached by scrolling."""
    problems = cut_widgets(variables.window, where)
    if variables.rows_canvas.winfo_height() < variables.option_entries[0].winfo_height():
        problems.append(f'{where}: the options are squeezed out of sight')
    if variables.option_entries[0].winfo_width() < variables.app.px(150):
        problems.append(f'{where}: the options are too narrow to write in')
    variables.page.see(variables.test_button)
    settle(root, 0.2)
    button, view = variables.test_button, variables.page.canvas
    below = button.winfo_rooty() + button.winfo_height() - view.winfo_rooty() - view.winfo_height()
    if below > SLACK:
        problems.append(f'{where}: "Testar" is {below} px out of reach')
    view.yview_moveto(0)
    return problems


def check(scale, geometry):
    problems = []
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        width, height = (int(n) for n in geometry.split('+')[0].split('x'))
        if root.winfo_screenwidth() < width or root.winfo_screenheight() < height:
            # Windows open at the screen's size: a smaller screen would test a window she can't have.
            print(f'skipped {geometry}: the screen is {root.winfo_screenwidth()}×{root.winfo_screenheight()}')
            root.destroy()
            return None
        root.tk.call('tk', 'scaling', scale * 96 / 72)
        a = App(root, Path(d))
        a.settings.update(font_size=16, auto_generate=False, drive_mode='off', template_tutorial_seen=True)
        VariableLibrary(a.home).save(EXAMPLE_VARIABLES)
        a.keys = {}  # the "codes are missing" hint is the longest one beside the buttons
        a.style()
        a.refit_layout()
        root.geometry(geometry)
        settle(root, 0.6)
        a.update_mode()
        settle(root)
        where = f'{geometry} at {scale:.0%}'
        problems += cut_widgets(root, f'{where}, empty day')
        a.rows = rows()
        a.refresh()
        a.summary = {
            'icon': 'check',
            'title': 'Pronto! 4 receitas buscadas',
            'text': '2 prontas · 1 para dar uma olhadinha · 1 precisa de você',
            'review': True,
            'export': 2,
            'retry': 0,
            'resend': 0,
            'saved': 0,
            'blocked': [],
        }
        a.show_summary()
        settle(root)
        problems += cut_widgets(root, f'{where}, list and summary')
        a.select_row(a.rows[2]['id'])
        settle(root, 0.5)
        problems += cut_widgets(root, f'{where}, recipe without a list')
        # A search running while she looks at a recipe.
        a.busy = True
        a.update_view()
        settle(root)
        problems += cut_widgets(root, f'{where}, recipe while searching')
        a.busy = False
        a.update_view()
        a.settings_window('routine')
        settle(root)
        for index, (key, _label) in enumerate(TABS):
            a.settings_tabs.select(index)
            settle(root, 0.2)
            problems += cut_widgets(a.settings_dialog, f'{where}, Configurações → {key}')
        a.settings_dialog.destroy()
        settle(root)
        editor = a.template_editor()
        settle(root, 0.6)
        for index in range(2):
            editor.tabs.select(index)
            settle(root, 0.3)
            problems += cut_widgets(editor.window, f'{where}, Modelos (aba {index + 1})')
        variables = VariablesWindow(a, editor.window)
        settle(root, 0.4)
        problems += check_variables(root, variables, f'{where}, Minhas variáveis')
        smallest = '{}x{}'.format(*variables.window.minsize())
        variables.window.geometry(smallest)
        settle(root, 0.5)
        problems += check_variables(
            root, variables, f'{where}, Minhas variáveis at its smallest ({smallest})'
        )
        variables.window.destroy()
        editor.window.destroy()
        a.shutdown()
    return problems


def main():
    assert len(EXAMPLE_VARIABLES[0]['name']) == MAX_NAME
    problems, checked = [], 0
    for scale, geometry in SETUPS:
        found = check(scale, geometry)
        if found is not None:
            checked += 1
            problems += found
    assert checked, 'the screen is smaller than every size this test checks'
    assert not problems, '\n'.join(problems)
    print(f'ok ({checked} of {len(SETUPS)} sizes)')


if __name__ == '__main__':
    main()
