"""Windows open finished and quickly (3.19): nothing moves, re-wraps or blinks once it is visible.

* Modelos opened maximised: at the final size before it is visible; afterwards no size changes,
  no text wrapped again, no re-wrap left waiting, and (Windows) the same frame it was built with;
* maximising the open window lays every piece out a couple of times, not in a long chase;
* every window and question uses the same path (``ui/present``): hidden until it is complete,
  shown in one frame, and never given another owner once visible (Windows re-creates it: a blink);
* the tour's card is placed once per step, straight in its spot; toasts begin where they slide from;
* Configurações builds only the section being looked at, within a budget of pieces and time.
"""

import sys
import tempfile
import time
import tkinter as tk
from collections import Counter
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.system import compositor
from receitas.ui import feedback, present, steady
from receitas.ui.app import App
from receitas.ui.settings.window import TABS
from receitas.ui.templates.variables import VariablesWindow
from receitas.ui.wizard import SetupWizard
from tests.helpers import button, descendants

WINDOWS = sys.platform == 'win32'
KEYS = [key for key, _ in TABS]
# Generous (shared test computers are slow): on an ordinary one it is a fraction of this.
SETTINGS_MS = 600
MODELOS_MS = 1500
SETTINGS_PIECES = 150  # every section built at once was more than 300


def pump(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.005)


class Watch:
    """What happens to a window from the moment it becomes visible."""

    def __init__(self):
        self.shown = {}  # window path -> (frame handle, size, re-wraps waiting)
        self.late = []

    def __enter__(self):
        reveal, configure, owner = present._reveal, tk.Misc._configure, tk.Wm.wm_transient
        watch = self

        def revealed(window):
            size = (window.winfo_width(), window.winfo_height())
            watch.waiting = [str(w.widget) for w in steady.waiting(window)]
            reveal(window)
            watch.shown[str(window)] = (compositor.frame_handle(window), size)
            for w in (window, *descendants(window)):
                w.bind('<Configure>', lambda e: watch.changed(e), add='+')

        def configured(self, cmd, cnf, kw):
            path = str(self)
            opened = any(path.startswith(w + '.') for w in watch.shown if w != '.')
            if kw and 'wraplength' in kw and opened and self.winfo_viewable():
                watch.late.append(f'wraplength {path}')
            return configure(self, cmd, cnf, kw)

        def transient(self, master=None):
            if master is not None and str(self) in watch.shown:
                watch.late.append(f'owner changed {self}')
            return owner(self, master)

        self.patches = [
            patch.object(present, '_reveal', revealed),
            patch.object(tk.Misc, '_configure', configured),
            patch.object(tk.Wm, 'wm_transient', transient),
            patch.object(tk.Wm, 'transient', transient),
        ]
        for p in self.patches:
            p.start()
        return self

    def changed(self, event):
        path = str(event.widget)
        if path in self.shown:
            # The window itself may be moved by the system: only another size counts.
            if (event.width, event.height) != self.shown[path][1]:
                self.late.append(f'window {event.width}x{event.height}')
        elif event.widget.winfo_viewable():  # (a tab made ready out of sight may still grow)
            self.late.append(f'{path} {event.width}x{event.height}+{event.x}+{event.y}')

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


def check_opening(root, name, open_it, get, wait=0.5):
    """Open a window; it must be shown complete, in one go, and stay exactly as it appeared."""
    with Watch() as watch:
        start = time.perf_counter()
        open_it()
        ms = (time.perf_counter() - start) * 1000
        window = get()
        assert not present.pending(window), f'{name} was never shown'
        assert watch.waiting == [], f'{name} appeared with texts still to wrap: {watch.waiting[:4]}'
        pump(root, wait)
        assert watch.late == [], f'{name} changed after appearing: {watch.late[:6]}'
    if WINDOWS:
        import ctypes

        handle = compositor.frame_handle(window)
        assert present.mode(window) == 'cloak', (name, present.mode(window))
        assert not compositor.cloaked(handle), f'{name} is still hidden'
        assert handle == watch.shown[str(window)][0], f'{name} was made again after appearing'
        layered = ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(handle), -20) & 0x80000
        assert not layered, f'{name} is see-through for life'
    assert window.winfo_viewable(), name
    return window, ms


def check_resize(root, window):
    """Another size: every piece gets its new one in a few passes, not in a long chase."""
    sizes, last = Counter(), {}

    def changed(event):
        # (macOS repeats the same event for everything inside a scrolling area: only real changes count.)
        path, spot = str(event.widget), (event.width, event.height, event.x, event.y)
        if last.get(path) != spot:
            last[path] = spot
            sizes[path] += 1

    for w in descendants(window):
        w.bind('<Configure>', changed, add='+')
    if WINDOWS:
        window.state('normal')
    else:
        window.geometry('1000x640')
    pump(root, 0.4)
    worst = sizes.most_common(3)
    assert not worst or worst[0][1] <= 4, f'the layout chases itself: {worst}'


def check_modelos(root, app):
    app.settings['template_tutorial_seen'] = True
    times = {}
    for geometry in ('', 'zoomed', 'zoomed'):
        app.settings['template_editor_geometry'] = geometry
        window, ms = check_opening(
            root, f'Modelos {geometry}', app.template_editor, lambda: app.template_window.window, wait=1.3
        )
        times[geometry] = ms
        editor = app.template_window
        assert editor.vars and editor.look_built, 'Aparência is there when it is needed'
        if geometry and WINDOWS:
            assert window.state() == 'zoomed'
            assert window.winfo_width() >= window.winfo_screenwidth() - 40
        if not geometry:
            app.template_window.close()
            pump(root, 0.2)
        else:
            check_resize(root, window)
            app.template_window.close()
            pump(root, 0.2)
    assert times['zoomed'] < MODELOS_MS, times
    return times['zoomed']


def check_settings(root, app):
    get = lambda: app.settings_dialog  # noqa: E731
    check_opening(root, 'Configurações', app.settings_window, get)  # warms the font and icon caches
    app.settings_dialog.destroy()
    window, ms = check_opening(root, 'Configurações', app.settings_window, get)
    tabs = app.settings_tabs
    pieces = len(list(descendants(window)))
    assert tabs.built() == [0], tabs.built()
    assert pieces < SETTINGS_PIECES, pieces
    assert ms < SETTINGS_MS, f'Configurações took {ms:.0f} ms'
    # Another section is built when it is first chosen, and kept.
    ai = KEYS.index('ai')
    tabs.select(ai)
    pump(root, 0.1)
    assert tabs.built() == [0, ai] and tabs.pages[ai].winfo_ismapped()
    inside = list(descendants(tabs.pages[ai]))
    tabs.select(0)
    tabs.select(ai)
    assert list(descendants(tabs.pages[ai])) == inside, 'built only once'
    # Closing forgets everything typed, and every section: it opens fresh next time.
    app.settings_form_vals['listen_videos'].set(not app.settings['listen_videos'])
    before = dict(app.settings)
    window.destroy()
    assert app.settings == before
    app.settings_window('credits')
    assert app.settings_tabs.built() == [KEYS.index('credits')]
    # Opened again for another section, it goes there.
    app.settings_window('routine')
    assert app.settings_tabs.select() == 0
    # Saving keeps whatever is in the sections that were never opened.
    app.settings_form_vals['author'].set('Ana') if 'author' in app.settings_form_vals else None
    app.settings['author'] = 'Ana'
    expected = dict(app.settings)
    keys = dict(app.keys)
    button(app.settings_dialog, 'Salvar configurações').invoke()
    pump(root, 0.2)
    assert not app.settings_dialog.winfo_exists()
    different = {k for k in expected if app.settings.get(k) != expected[k]}
    assert different <= {'author'}, different
    assert app.keys == keys
    return ms


def check_every_window(root, app):
    # (one at a time, as they are used)
    for name, open_it, get in (
        ('Sobre', app.about, lambda: app.about_dialog),
        ('Estatísticas', app.stats_window, lambda: app.stats_dialog),
        ('Procurar', app.search_window, lambda: app.search_dialog),
        ('Calendário', app.calendar_window, lambda: app.calendar_dialog),
        ('Como usar', app.help, lambda: app.guide_dialog),
    ):
        if name == 'Estatísticas':  # its numbers are read in the background, then fill the page
            open_it()
            pump(root, 0.5)
        else:
            check_opening(root, name, open_it, get)
        get().destroy()
        pump(root, 0.1)
    editor = app.template_editor()
    pump(root)
    made = []
    window, _ = check_opening(
        root,
        'Minhas variáveis',
        lambda: made.append(VariablesWindow(app, editor.window)),
        lambda: made[0].window,
    )
    made[0].close()
    editor.close()
    pump(root, 0.2)
    guide = []
    check_opening(root, 'Guia', lambda: guide.append(SetupWizard(app)), lambda: guide[0].w)
    guide[0].w.destroy()
    pump(root, 0.2)

    # A message: shown once, complete, over its window, and it waits for the answer.
    late = []

    def answer():
        dialog = next(x for x in root.winfo_children() if isinstance(x, tk.Toplevel) and x.winfo_viewable())
        late.extend(watch.late)
        assert not present.pending(dialog)
        dialog.destroy()

    with Watch() as watch:
        root.after(500, answer)
        feedback.show_error(app, 'disk')
    assert len(watch.shown) == 1 and late == [], (watch.shown, late)

    # A window that fails while it is built is never left invisible.
    broken = tk.Toplevel(root)
    with patch.object(present, 'SAFETY_MS', 50):
        present.prepare(app, broken)
    pump(root, 0.4)
    assert broken.winfo_viewable()
    broken.destroy()


def check_tour(root, app):
    editor = app.template_editor()
    pump(root)
    places = []
    original = tk.Place.place_configure

    def placed(self, cnf=None, **kw):
        if isinstance(self, (tk.Frame, ttk.Frame)):
            places.append((str(self), dict(kw)))
        return original(self, cnf or {}, **kw)

    with patch.object(tk.Place, 'place_configure', placed), patch.object(tk.Place, 'place', placed):
        for step in range(3):
            places.clear()
            tour = editor.start_tutorial() if step == 0 else tour  # noqa: F821
            if step:
                tour.next()
            card = str(tour.card)
            mine = [kw for path, kw in places if path == card]
            assert len(mine) == 1, (step, mine)
            spot = (mine[0]['x'], mine[0]['y'])
            assert spot != (0, 0)
            pump(root, 0.3)
            assert (tour.card.winfo_x(), tour.card.winfo_y()) == spot
            cards = [p for p, kw in places if 'width' in kw and 'height' not in kw]
            assert set(cards) == {card}, 'only one card'
            # Whole, inside the window, and its texts fit.
            assert tour.card.winfo_x() + tour.card.winfo_width() <= editor.window.winfo_width()
            assert tour.card.winfo_height() >= tour.card.winfo_reqheight() - 2
    tour.close()
    editor.close()
    pump(root, 0.2)


def check_recipe_list(root, app):
    """Opening the review panel: the cards take their new width along with everything else."""
    app.rows = parse_email('\n'.join(f'https://youtu.be/{i:011d} (Receita {i})' for i in range(6)))[0]
    app.refresh()
    app.update_view()
    root.geometry('1240x800')
    pump(root, 0.5)
    canvas = app.recipes.canvas
    for change in (lambda: app.select_row(app.rows[0]['id']), app.back_to_list):
        change()
        root.update()
        root.update()
        assert app.recipes.width_job is None, 'the cards would move a moment later'
        assert int(canvas.itemcget(app.recipes.window, 'width')) == canvas.winfo_width()


def check_toast(root, app):
    app.settings['reduce_motion'] = False
    spots = []
    original = tk.Place.place_configure

    def placed(self, cnf=None, **kw):
        if self is app.toaster.holder and 'y' in kw:
            spots.append(kw['y'])
        return original(self, cnf or {}, **kw)

    with patch.object(tk.Place, 'place_configure', placed), patch.object(tk.Place, 'place', placed):
        app.toast('Tudo certo', 'info')
        pump(root, 0.6)
    assert spots == sorted(spots, reverse=True), f'a toast only moves up into place: {spots}'
    app.toaster.dismiss_all()


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        present.prepare(None, root)
        app = App(root, Path(d))
        app.settings['window_geometry'] = ''
        present.present(app, root)
        pump(root)
        assert root.winfo_viewable(), 'the main window is there'
        settings_ms = check_settings(root, app)
        modelos_ms = check_modelos(root, app)
        check_every_window(root, app)
        check_tour(root, app)
        check_recipe_list(root, app)
        check_toast(root, app)
        app.close()
    print(
        f'gui_window_opening ok (Configurações {settings_ms:.0f} ms, Modelos maximised {modelos_ms:.0f} ms)'
    )


if __name__ == '__main__':
    main()
