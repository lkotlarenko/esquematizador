"""Polish in the real window (3.9, made Windows-friendly in 3.10).

New windows appear complete and fully opaque; a card's border warms on hover without hiding
the selection; the spinner turns and the empty progress bar shimmers only while busy; the
special-week band draws and moves. Things that would move or resize whole containers (the summary
card, Settings sections, wizard steps) appear at once instead, because Windows repaints every
control inside them on each frame. None of it redraws the recipe cards, and with "Menos animação"
everything happens at once.
"""

import tempfile
import time
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from receitas.domain import seasons
from receitas.domain.parsing import parse_email
from receitas.ui import present
from receitas.ui.app import App
from receitas.ui.seasonal import LAST

SUMMARY = {
    'icon': 'check',
    'title': 'Pronto! 2 receitas buscadas',
    'text': '2 prontas',
    'review': False,
    'export': 2,
}


def pump(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def alpha(window):
    return float(window.attributes('-alpha'))


def main():
    with tempfile.TemporaryDirectory() as d, patch.object(seasons, 'today', lambda: date(2026, 10, 1)):
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1100x760')
        a.settings['reduce_motion'] = False
        a.rows = parse_email('https://youtu.be/Abc123xyz_0 (Bolo)\nhttps://youtu.be/Def456uvw-1 (Torta)')[0]
        a.refresh()
        pump(root, 0.4)
        refreshes = a.refresh_count
        vid = a.rows[0]['id']

        # 1. A new window stays out of sight until it is complete, then appears fully opaque.
        w = tk.Toplevel(root)
        present.prepare(a, w)
        ttk.Label(w, text='Olá').pack()
        root.update()
        assert not w.winfo_viewable(), 'nothing is seen while it is being built'
        present.present(a, w)
        assert w.winfo_viewable() and alpha(w) == 1.0 and not a.motion.running
        w.destroy()
        a.about()
        pump(root, 0.5)
        assert alpha(a.about_dialog) == 1.0
        a.about_dialog.destroy()

        # 2. Hover: one style swap on that card; the selection always wins; nothing is redrawn.
        card = a.recipes.card(vid)
        card.event_generate('<Enter>')
        assert str(card.cget('style')) == 'CardHover.TFrame'
        with patch.object(card, 'winfo_containing', return_value=card.title):
            card.event_generate('<Leave>')  # moved onto the title: still over the card
        assert card.hovered
        with patch.object(card, 'winfo_containing', return_value=None):
            card.event_generate('<Leave>')
        assert str(card.cget('style')) == 'Card.TFrame' and not card.hovered
        assert a.refresh_count == refreshes, 'fade and hover must not redraw the cards'
        card._set_hover(True)
        a.recipes.selection_set(vid)
        assert str(card.cget('style')) == 'CardSelected.TFrame'
        card.set_selected(False)
        assert str(card.cget('style')) == 'CardHover.TFrame'
        card._set_hover(False)

        # 3. The summary card appears in place at once: nothing re-lays out the window frame by frame
        #    (on Windows every frame repainted all the cards, which stuttered).
        #    No recipe open: on a small screen an open recipe takes the summary's room on purpose.
        a.current = None
        a.recipes.selection_clear()
        a.load_editor(None)
        a.summary = dict(SUMMARY)
        a.show_summary()
        assert a.summary_card.winfo_manager() and not a.motion.running
        a.dismiss_summary()

        # 4. Busy: the spinner turns and the empty bar shimmers; both stop once idle.
        arc = a.progress_icon.arc
        a.busy = True
        a.completed_count = 0
        a.progress.configure(maximum=3, value=0)
        a.update_view()
        a.kick_animation()
        start = a.progress_icon.itemcget(arc, 'start')
        pump(root, 0.4)
        assert a.progress_icon.itemcget(arc, 'start') != start, 'the spinner turns'
        assert a.progress.itemcget(a.progress.glow, 'state') == 'normal', 'the empty bar shimmers'
        a.completed_count = 1
        a.progress.configure(value=1)
        pump(root, 0.2)
        assert a.progress.itemcget(a.progress.glow, 'state') == 'hidden', 'no shimmer once one is done'
        a.busy = False
        a.update_view()
        pump(root, 0.3)
        assert a.anim_id is None, 'no timer while idle'

        # 5. Settings: a section is shown at once (no container moving under the pointer).
        a.settings_window('routine')
        pump(root, 0.5)
        tabs = a.settings_tabs
        tabs.select(3)
        assert tabs.pages[3].winfo_manager() == 'pack' and not a.motion.running
        tabs.select(1)
        tabs.select(5)  # quick clicks: only the last section stays
        assert [i for i, p in enumerate(tabs.pages) if p.winfo_manager()] == [5]
        a.settings_dialog.destroy()

        # 6. Wizard: the next step is simply there.
        a.onboarding()
        pump(root, 0.4)
        wizard = a.setup_wizard
        wizard.move(1)
        assert wizard.canvas.coords(wizard.item)[0] == 0 and not a.motion.running
        wizard.w.destroy()
        pump(root, 0.1)

        # 7. Every season draws its own motif; drifting shapes fade near the edges; hearts rise.
        # The band stays small and bounded: a fixed number of canvas shapes that never grows while
        # it runs, and each frame stays a fraction of a millisecond.
        band = a.season_band
        motifs = {
            'natal': {'bulb', 'snow', 'flake'},
            'ano_novo': {'confetti', 'sparkle', 'burst'},
            'pascoa': {'petal', 'egg'},
            'maes': {'heart', 'glint'},
            'junina': {'flag', 'flame', 'spark'},
        }
        for season, kinds in motifs.items():
            band.set_season(season)
            band.stop()
            assert {item['kind'] for item in band.items} == kinds, (season, band.items[:2])
            shapes = len(band.find_all())
            assert len(band.items) <= 70 and shapes <= 160, (season, len(band.items), shapes)
            before = {item['id']: item.get('y') for item in band.items}
            started = time.perf_counter()
            for _ in range(200):
                band.step()
            per_frame = (time.perf_counter() - started) / 200
            assert per_frame < 0.004, f'{season}: {per_frame * 1000:.2f} ms per frame'
            assert len(band.find_all()) == shapes, f'{season}: the band grew while it ran'
            if season == 'maes':
                moved = [i for i in band.items if before[i['id']] is not None and i['y'] < before[i['id']]]
                assert moved, 'hearts rise'
            drifting = [i for i in band.items if i.get('moving')]
            if drifting:
                assert {i['level'] for i in drifting} & set(range(1, LAST + 1)), f'{season}: nothing faded'
                assert any(i['level'] == 0 for i in drifting), f'{season}: everything faded'
        band.set_season(None)
        assert not band.items and not band.animating

        a.close()
    print(
        'Polish: windows shown complete, card hover, instant summary and pages, spinner and shimmer, seasonal motifs OK'
    )


if __name__ == '__main__':
    main()
