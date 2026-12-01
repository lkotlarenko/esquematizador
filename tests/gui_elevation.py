"""3.9 polish in the real window.

New windows fade in and always end fully opaque; a card's border warms on hover without hiding
the selection; the summary card opens with a short height tween; the spinner turns and the empty
progress bar shimmers only while busy; Settings sections and wizard steps slide in and settle into
the normal layout; every seasonal motif is drawn and moves. None of it redraws the recipe cards,
and with "Menos animação" everything happens at once.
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
from receitas.ui.app import App
from receitas.ui.motion import fade_in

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

        # 1. A new window starts see-through, fades in on the shared timer and ends fully opaque.
        #    (Where the system has no window opacity, e.g. a bare X server, it simply appears.)
        probe = tk.Toplevel(root)
        probe.attributes('-alpha', 0.5)
        see_through = alpha(probe) < 0.9
        probe.destroy()
        w = tk.Toplevel(root)
        fade_in(a, w)
        assert alpha(w) == (0.0 if see_through else 1.0)
        ttk.Label(w, text='Olá').pack()
        pump(root, 0.05)
        assert a.motion.running == see_through, 'the fade runs on the motion timer, only when it can show'
        pump(root, 0.5)
        assert alpha(w) == 1.0 and not a.motion.running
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

        # 3. The summary card opens with a short height tween, then keeps its natural size.
        a.summary = dict(SUMMARY)
        a.show_summary()
        assert a.summary_card.winfo_manager() and a.motion.running
        assert not a.summary_card.pack_propagate()
        pump(root, 0.5)
        assert a.summary_card.pack_propagate() and not a.motion.running
        assert a.summary_card.winfo_height() >= a.summary_card.winfo_reqheight() - 1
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

        # 5. Settings: a section slides in as one piece, then settles into the normal layout.
        a.settings_window('routine')
        pump(root, 0.5)
        tabs = a.settings_tabs
        tabs.select(3)
        page = tabs.pages[3]
        assert page.winfo_manager() == 'place' and a.motion.running
        pump(root, 0.5)
        assert page.winfo_manager() == 'pack'
        assert not any(p.winfo_manager() for p in tabs.pages if p is not page)
        tabs.select(1)
        tabs.select(5)  # quick clicks: only the last section stays
        pump(root, 0.5)
        assert [i for i, p in enumerate(tabs.pages) if p.winfo_manager()] == [5]
        a.settings_dialog.destroy()

        # 6. Wizard: the next step slides in (one canvas item moves) and ends in place.
        a.onboarding()
        pump(root, 0.4)
        wizard = a.setup_wizard
        wizard.move(1)
        assert wizard.canvas.coords(wizard.item)[0] > 0
        pump(root, 0.5)
        assert wizard.canvas.coords(wizard.item)[0] == 0
        wizard.w.destroy()
        pump(root, 0.1)

        # 7. Every season draws its own motif; drifting shapes fade near the edges; hearts rise.
        band = a.season_band
        motifs = {
            'natal': {'bulb', 'snow'},
            'ano_novo': {'confetti', 'sparkle'},
            'pascoa': {'petal', 'egg'},
            'maes': {'heart'},
            'junina': {'flag'},
        }
        for season, kinds in motifs.items():
            band.set_season(season)
            band.stop()
            assert {item['kind'] for item in band.items} == kinds, (season, band.items[:2])
            before = {item['id']: item.get('y') for item in band.items}
            for _ in range(60):
                band.step()
            if season == 'maes':
                moved = [i for i in band.items if before[i['id']] is not None and i['y'] < before[i['id']]]
                assert moved, 'hearts rise'
            drifting = [i for i in band.items if i.get('moving')]
            if drifting:
                assert {i['level'] for i in drifting} & {1, 2, 3}, f'{season}: nothing faded near the edges'
                assert any(i['level'] == 0 for i in drifting), f'{season}: everything faded'
        band.set_season(None)
        assert not band.items and not band.animating

        # 8. "Menos animação": everything happens at once.
        a.settings['reduce_motion'] = True
        w = tk.Toplevel(root)
        fade_in(a, w)
        assert alpha(w) == 1.0
        w.destroy()
        a.summary = dict(SUMMARY)
        a.show_summary()
        assert not a.motion.running and a.summary_card.pack_propagate()
        a.dismiss_summary()
        a.settings_window('routine')
        pump(root, 0.2)
        a.settings_tabs.select(4)
        assert a.settings_tabs.pages[4].winfo_manager() == 'pack' and not a.motion.running
        a.settings_dialog.destroy()
        a.close()
    print(
        'Polish: fade-in, card hover, summary opening, spinner and shimmer, page slides, seasonal motifs OK'
    )


if __name__ == '__main__':
    main()
