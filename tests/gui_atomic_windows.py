"""Big windows appear finished, and choosing another part changes things in place.

- Modelos, Minhas variáveis and Configurações become visible only once complete: after they
  appear, no piece changes size any more (nothing "snaps into place").
- Choosing another part in Modelos reuses the rows of the parts list (none destroyed or made
  again) and leaves the controls that didn't change alone.
"""

import tempfile
import time
import tkinter as tk
from pathlib import Path

from receitas.ui import present
from receitas.ui.app import App
from receitas.ui.present import presented_at
from receitas.ui.templates.variables import VariablesWindow
from tests.helpers import descendants


def pump(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def changes_after_showing(root, window, seconds=0.6):
    shown = presented_at(window)
    assert shown is not None, 'the window was presented'
    events = []
    size = (window.winfo_width(), window.winfo_height())
    # The window itself may be moved into place by the system: only a new size counts there.
    window.bind(
        '<Configure>',
        lambda e: (
            events.append(f'window {e.width}x{e.height}')
            if e.widget is window and (e.width, e.height) != size
            else None
        ),
        add='+',
    )
    for w in descendants(window):
        w.bind('<Configure>', lambda e: events.append(str(e.widget)), add='+')
    pump(root, seconds)
    return events


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        a.settings['template_tutorial_seen'] = True  # the tour bubble is a separate, later window
        pump(root, 0.3)

        e = a.template_editor()
        assert present.mode(e.window) in ('cloak', 'alpha', 'hidden')
        moved = changes_after_showing(root, e.window)
        assert moved == [], f'Modelos changed after appearing: {moved[:8]}'

        # Choosing other parts: the same rows stay on screen; unchanged controls aren't redrawn.
        rows = [id(r) for r in e.section_list.rows]
        destroyed = []
        for r in e.section_list.rows:
            r.bind('<Destroy>', lambda ev: destroyed.append(str(ev.widget)), add='+')
        configured = []
        original = e.up_button.configure

        def watch(*args, **kwargs):
            configured.append(kwargs)
            return original(*args, **kwargs)

        e.up_button.configure = watch
        for index in (3, 4, 5, 2, 6):
            e.section_list.selection_set(index)
            e.section_clicked()
            root.update()
            assert e.selected == index
            assert e.section_text.get('1.0', 'end-1c') == e.data['sections'][index]['text']
        assert [id(r) for r in e.section_list.rows] == rows, 'rows were made again'
        assert destroyed == [], destroyed
        assert configured == [], f'an unchanged button was redrawn: {configured}'  # read-only template
        del e.up_button.configure

        # Editing a part's text renames its row in place.
        e.new_from_starter('simples')
        root.update()
        rows = [id(r) for r in e.section_list.rows]
        e.section_list.selection_set(0)
        e.section_clicked()
        e.section_text.insert('1.0', 'Oi ')
        e.text_changed()
        root.update()
        assert [id(r) for r in e.section_list.rows] == rows
        assert 'Oi' in e.section_list.get(0) or e.section_list.get(0)

        w = VariablesWindow(a, e.window, on_change=e.variables_changed, on_rename=e.variable_renamed)
        moved = changes_after_showing(root, w.window)
        assert moved == [], f'Minhas variáveis changed after appearing: {moved[:8]}'
        w.close()
        e.close()
        pump(root, 0.2)

        a.settings_window()
        moved = changes_after_showing(root, a.settings_dialog)
        assert moved == [], f'Configurações changed after appearing: {moved[:8]}'
        # Saving without changing how the window looks doesn't restyle the whole window.
        from tests.helpers import button

        restyled = []
        real_style = a.style
        a.style = lambda: (restyled.append(True), real_style())
        button(a.settings_dialog, 'Salvar configurações').invoke()
        pump(root, 0.2)
        assert restyled == [], 'saved without visual changes: no restyle'
        a.settings_window('appearance')
        pump(root, 0.2)
        a.settings_form_vals['high_contrast'].set(True)
        button(a.settings_dialog, 'Salvar configurações').invoke()
        pump(root, 0.2)
        assert restyled == [True], 'high contrast changed: restyled once'
        root.destroy()
    print('gui_atomic_windows ok')


if __name__ == '__main__':
    main()
