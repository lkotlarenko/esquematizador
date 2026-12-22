"""Seasonal themes through the real window: real date only, the switch, calm motion, no lag."""

import tempfile
import time
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from receitas.domain import seasons
from receitas.domain.parsing import parse_email
from receitas.ui.app import App
from tests import QUESTIONS
from tests.helpers import button, check_button, descendants, labels

CHRISTMAS = date(2026, 12, 24)


def settle(root, n=20):
    for _ in range(n):
        root.update()
        time.sleep(0.01)


def main():
    with (
        patch.object(seasons, 'today', lambda: CHRISTMAS),
        patch.object(seasons, 'now', lambda: datetime(2026, 12, 24, 20, 30)),
        tempfile.TemporaryDirectory() as d,
    ):
        root = tk.Tk()
        a = App(root, Path(d))
        a.settings['author'] = 'Ana Souza'
        a.update_view()
        settle(root)
        # Christmas week: red accents, the band with snow, a warm greeting with her name.
        assert a.active_season == 'natal' and a.colors['accent'] == '#b3263a'
        assert a.season_band.winfo_manager() and a.season_band.items
        assert a.compose_title.cget('text').startswith('Feliz Natal, Ana! ')
        assert a.season_band.animating
        # Looking at another day's recipes never changes theme or greeting (only the real date counts).
        a.change_day('2026-06-24')
        settle(root)
        assert a.active_season == 'natal' and a.compose_title.cget('text').startswith('Feliz Natal, Ana!')
        a.change_day('2026-12-24')
        # The week before the day is decorated just the same, but nobody is wished anything early;
        # a window left open over midnight says the right words by itself.
        with (
            patch.object(seasons, 'today', lambda: date(2026, 12, 22)),
            patch.object(seasons, 'now', lambda: datetime(2026, 12, 22, 9)),
        ):
            a.watch_season()
            settle(root)
            assert a.active_season == 'natal' and a.season_band.items
            assert a.compose_title.cget('text').startswith('Bom dia, Ana! Já em clima de Natal. Cole aqui')
        a.watch_season()
        assert a.compose_title.cget('text').startswith('Feliz Natal, Ana! ')
        # No name: tidy, no stray comma.
        a.settings['author'] = ''
        a.update_view()
        assert a.compose_title.cget('text').startswith('Feliz Natal! ')
        # The band rests while a search runs (no work at all for the snow).
        a.busy = True
        before = a.season_band.tick_count
        settle(root, 40)
        assert a.season_band.tick_count == before, 'snow moved during a search'
        a.busy = False
        settle(root, 30)
        assert a.season_band.tick_count > before
        # "Menos animação": the decorations stay, completely still.
        a.settings['reduce_motion'] = True
        a.style()
        settle(root)
        assert a.season_band.items and not a.season_band.animating
        a.settings['reduce_motion'] = False
        # Configurações → Aparência: the switch and the name field.
        a.settings_window('appearance')
        settle(root)
        w = a.settings_dialog
        texts = labels(w)
        assert 'Seu nome' in texts
        # The switch keeps the surprise: no list of special dates anywhere in the window.
        assert not any(word in ' '.join(texts) for word in ('Natal', 'Páscoa', 'Junina', 'Mães', 'Ano Novo'))
        switch = check_button(w, 'Desativar temas especiais (não recomendado)')
        switch.invoke()
        label = next(
            x for x in descendants(w) if isinstance(x, tk.ttk.Label) and x.cget('text') == 'Seu nome'
        )
        siblings = label.master.winfo_children()
        row = siblings[siblings.index(label) + 1]
        name = next(e for e in descendants(row) if isinstance(e, tk.ttk.Entry))
        name.delete(0, 'end')
        name.insert(0, 'Ana Souza')
        button(w, 'Salvar configurações').invoke()
        settle(root)
        assert a.settings['seasonal_themes_off'] and a.settings['author'] == 'Ana Souza', (
            QUESTIONS,
            a.settings['seasonal_themes_off'],
            a.settings['author'],
        )
        assert a.active_season is None and not a.season_band.winfo_manager()
        # Turned off at once: no timer left running and nothing drawn in the hidden band.
        assert not a.season_band.animating and not a.season_band.items and not a.season_band.find_all()
        assert a.colors['accent'] != '#b3263a'
        # The greeting still knows the date; only the decorations are off.
        assert a.compose_title.cget('text').startswith('Feliz Natal, Ana!')
        # "Abrir pasta das receitas" appears once a document exists.
        a.rows = parse_email('https://youtu.be/Abc123xyz_0 (Bolo)')[0]
        a.rows[0].update(status='saved', file=str(Path(d) / 'x.docx'), approved=True)
        a.refresh()
        settle(root)
        assert a.folderbtn.winfo_manager() and a.folderbtn.cget('text') == 'Abrir pasta das receitas'
        a.shutdown()
    # An ordinary day: no band, the usual colours.
    with patch.object(seasons, 'today', lambda: date(2026, 9, 15)), tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        settle(root)
        assert a.active_season is None and not a.season_band.winfo_manager()
        a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
