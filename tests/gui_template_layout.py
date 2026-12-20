"""Template editor on a small laptop screen (1366×768) at 100/125/150 % text, the tour, the wizard hook."""

import faulthandler
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.config.defaults import DEFAULTS
from receitas.config.store import ConfigStore
from receitas.ui import scrolling
from receitas.ui.app import App
from receitas.ui.doc_preview import SAMPLES
from receitas.ui.tutorial import STEPS
from receitas.ui.wizard import SetupWizard

SCREEN = (1366, 728)  # 768 minus the taskbar


def settle(root, n=20):
    for _ in range(n):
        root.update()
        time.sleep(0.01)


class Wheel:
    def __init__(self, widget, delta):
        self.widget = widget
        self.delta = delta
        self.num = 0
        self.x_root = widget.winfo_rootx() + widget.winfo_width() // 2
        self.y_root = widget.winfo_rooty() + widget.winfo_height() // 2


def check_scale(scale, home):
    root = tk.Tk()
    root.tk.call('tk', 'scaling', 96 * scale / 72)
    a = App(root, home)
    a.no_open = True
    e = a.template_editor()
    e.window.geometry('+0+0')
    settle(root, 40)
    w = e.window
    # The window fits the screen.
    assert w.winfo_width() <= SCREEN[0] and w.winfo_height() <= SCREEN[1], (
        scale,
        w.winfo_width(),
        w.winfo_height(),
    )
    # The tour is offered the first time (the first scale only: it remembers afterwards).
    if e.tutorial is not None:
        e.tutorial.close()
    # Make a copy so everything can be edited.
    e.duplicate()
    settle(root)
    assert not e.readonly
    lst = e.section_list
    # The parts list always shows at least seven roomy rows (the 3.6 list collapsed to 1 px).
    row = a.px(lst.ROW)
    assert lst.canvas.winfo_height() >= 7 * row - 2, (scale, lst.canvas.winfo_height(), row)
    assert lst.size() == len(e.data['sections'])
    # Subir / Descer are real, labelled buttons.
    assert 'Subir' in e.up_button.cget('text') and 'Descer' in e.down_button.cget('text')
    kinds = [s['kind'] for s in e.data['sections']]
    lst.selection_set(0)
    e.section_clicked()
    e.down_button.invoke()
    assert [s['kind'] for s in e.data['sections']][:2] == [kinds[1], kinds[0]] and e.selected == 1
    e.up_button.invoke()
    assert [s['kind'] for s in e.data['sections']] == kinds
    # Clicking a row selects that part.
    lst.rows[2].label.event_generate('<Button-1>')
    settle(root, 3)
    assert e.selected == 2 and lst.curselection() == (2,)
    # Long names end in "…" instead of being cut.
    for r in lst.rows:
        assert a.bodyfont.measure(r.label.cget('text')) <= lst.canvas.winfo_width(), r.label.cget('text')
    # The wheel over the list scrolls the list (it has more parts than rows).
    if lst.size() > 7 and scrolling.can_scroll(lst.canvas, 1):
        before = lst.canvas.yview()[0]
        assert scrolling.wheel(Wheel(lst.rows[1].label, -120)) == 'break'
        settle(root, 3)
        assert lst.canvas.yview()[0] > before, 'wheel did not scroll the parts list'
    # The wheel over the text tab's page scrolls that page (any child widget, even ones made later).
    page = e.text_page
    if scrolling.can_scroll(page.canvas, 1):
        before = page.canvas.yview()[0]
        scrolling.wheel(Wheel(e.chips[-1] if e.chips[-1].winfo_ismapped() else page.inner, -120))
        settle(root, 3)
        assert page.canvas.yview()[0] >= before
    # Every tab opens; the preview is beside the tabs on wide windows, in its own tab otherwise.
    e.tabs.select(e.look_page)
    settle(root, 3)
    e.show_preview()
    settle(root, 3)
    assert e.preview_box.winfo_ismapped(), (
        'preview hidden',
        scale,
        e.wide,
        e.body.winfo_width(),
        e.preview_box.winfo_manager(),
        e.tabs.select(),
    )
    assert e.word_button.winfo_ismapped()
    # A double click on "Ver no Word" makes one sample, not two.
    e.word_button.invoke()
    e.word_button.invoke()
    e.open_in_word()
    assert len(list((Path(a.home) / SAMPLES).glob('*.docx'))) == 1
    assert str(e.word_button.cget('state')) == 'disabled'
    a.shutdown()


def main():
    # If anything ever hangs on a CI machine, print where instead of a silent timeout.
    faulthandler.dump_traceback_later(100, exit=True)
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        ConfigStore(home).save(dict(DEFAULTS, theme='light', output=str(home / 'out')), {})
        (home / 'onboarding.json').write_text('{}')
        with (
            patch.object(tk.Misc, 'winfo_screenwidth', lambda self: SCREEN[0]),
            patch.object(tk.Misc, 'winfo_screenheight', lambda self: SCREEN[1]),
        ):
            for scale in (1.0, 1.25, 1.5):
                check_scale(scale, home / f's{int(scale * 100)}')

        # --- The tour -------------------------------------------------------------------
        root = tk.Tk()
        a = App(root, home)
        e = a.template_editor()
        settle(root, 60)
        t = e.tutorial
        assert t is not None and t.first, 'tour not offered the first time'
        assert t.never_box.winfo_ismapped()
        for i, (key, title, _text) in enumerate(STEPS):
            assert t.index == i and t.title.cget('text') == title
            # The rounded outline surrounds the control the step talks about, a small gap outside it.
            ring, thickness = t.ring[0], max(2, a.px(2.5))
            top = t.widget.winfo_rooty() - e.window.winfo_rooty() - a.px(3) - thickness
            assert abs(ring.winfo_y() - top) <= 2, (ring.winfo_y(), top)
            assert all(c.winfo_ismapped() for c in t.corners), 'the rounded corners are drawn'
            if key == 'look':
                assert e.tabs.select() == str(e.look_page)
            t.next()
            settle(root, 3)
        assert t.closed and a.settings['template_tutorial_seen']
        assert ConfigStore(home).load([])[0]['template_tutorial_seen']  # remembered
        e.close()
        settle(root)
        e = a.template_editor()
        settle(root, 60)
        assert e.tutorial is None, 'offered again after finishing'
        e.tutorial_button.invoke()
        settle(root, 5)
        assert e.tutorial is not None and e.tutorial.never_box is None
        # Switching to dark while the editor and the tour are open repaints them.
        a.settings['theme'] = 'dark'
        a.style()
        settle(root, 5)
        assert e.window.cget('bg') == a.colors['bg']
        assert e.section_list.canvas.cget('bg') == a.colors['field']
        assert e.tutorial.ring[0].cget('bg') == a.colors['accent']
        e.tutorial.back()  # nothing before step 1
        assert e.tutorial.index == 0
        e.tutorial.close()
        e.close()
        settle(root)

        # "Não mostrar novamente" on the first offer also stops it.
        a.settings['template_tutorial_seen'] = False
        e = a.template_editor()
        settle(root, 60)
        e.tutorial.never.set(True)
        e.tutorial.close_button.invoke()
        assert a.settings['template_tutorial_seen']
        e.close()
        settle(root)

        # --- Setup wizard: shortcut to the templates with the tour ------------------------
        wz = SetupWizard(a, first=True, start=6)
        settle(root, 10)
        assert wz.templates_button.winfo_exists()
        wz.output.set(str(home / 'docs'))
        wz.author.set('Pessoa Exemplo')  # the name is required
        with patch('receitas.ui.wizard.window.feedback.ask', return_value=True):
            wz.templates_button.invoke()
        settle(root, 60)
        editor = a.template_window
        assert editor.window.winfo_exists() and editor.tutorial is not None, 'editor or tour not opened'
        editor.tutorial.close()
        editor.close()
        a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
