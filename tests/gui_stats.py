"""Estatísticas, the time-saved line, metrics recorded by a real search, and Créditos."""

import json
import tempfile
import threading
import time
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from receitas import __version__
from receitas.domain.parsing import parse_email
from receitas.texts import AI_NOTICE, CREDIT
from receitas.ui.app import App
from receitas.ui.credit import CreditLine
from tests.helpers import button, descendants, labels


def recipe(i, name, channel, speech=False):
    r = parse_email(f'https://youtu.be/{i:011d}')[0][0]
    r.update(
        name=name,
        channel=channel,
        status='grounded',
        ingredients='2 ovos\n1 xícara de açúcar\n2 xícaras de farinha',
        source_kind='transcript' if speech else 'description',
    )
    return r


def wait_loaded(root, a, seconds=5):
    deadline = time.monotonic() + seconds
    while a.stats_data is None and time.monotonic() < deadline:
        root.update()
        time.sleep(0.01)
    root.update()
    assert a.stats_data is not None, 'statistics never loaded'


def main():
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        days = home / 'days'
        days.mkdir()
        today = date.today()
        old = (today - timedelta(days=400)).isoformat()
        # History written by an older version: no metrics at all. It must still count.
        (days / f'{old}.json').write_text(
            json.dumps(
                [recipe(1, 'Bolo de fubá', 'Canal Antigo'), recipe(2, 'Bolo de milho', 'Canal Antigo', True)]
            ),
            encoding='utf-8',
        )
        root = tk.Tk()
        a = App(root, home)
        a.settings.update(auto_generate=False, reduce_motion=True)
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        root.update()

        # A real search records small, private metrics on each recipe.
        a.rows = parse_email('https://youtu.be/00000000010 (Torta de frango)\nhttps://youtu.be/00000000011')[
            0
        ]
        a.persist()

        def fetch(ids, key, **_):
            return {
                i: {'title': 'Pão de queijo', 'channelTitle': 'Canal Novo', 'description': '2 ovos'}
                for i in ids
            }

        def ex(r, s, k):
            return {
                'ingredients': '2 ovos',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'status': 'grounded',
                'note': 'Lista localizada.',
            }

        with (
            patch('receitas.ui.workers.search.youtube', fetch),
            patch('receitas.services.pipeline.extract', ex),
        ):
            a.process()
            deadline = time.monotonic() + 10
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
        assert not a.busy
        for r in a.rows:
            m = r['metrics']
            assert m['source'] == 'description' and m['ingredients'] == 1 and 0 <= m['seconds'] < 30, m
        saved = json.loads((days / f'{a.iso}.json').read_text(encoding='utf-8'))
        assert all('metrics' in r for r in saved)
        # Tiny lists by a fast app: about 4 minutes saved, said in plain words on the summary card.
        root.update()
        assert a.summary_saved.winfo_manager(), 'time-saved line hidden'
        assert a.summary_saved.cget('text') == 'Você economizou cerca de 4 minutos nesta lista.', (
            a.summary_saved.cget('text')
        )

        # Estatísticas: from the menu, this month by default.
        # History is read in the background: first a calm "Carregando…", then the numbers.
        # (The load waits for the check: a fast one finishes while the window is still opening.)
        read, load = threading.Event(), a.load_stats_days
        with patch.object(a, 'load_stats_days', lambda *args: read.wait(20) and load(*args)):
            a.menu.invoke(a.menu_actions['stats'])
            assert a.stats_data is None and 'Carregando os números…' in labels(a.stats_dialog)
            read.set()
            wait_loaded(root, a)
        root.update()
        wait_loaded(root, a)
        w = a.stats_dialog
        assert w.winfo_exists() and w.title() == 'Estatísticas'
        texts = labels(w)
        assert 'Receitas organizadas' in texts and '2' in texts, texts
        assert 'Tempo economizado' in texts and 'Dias com receitas' in texts
        assert a.stats_summary['channels'] == [('Canal Novo', 2)], a.stats_summary['channels']
        words = {w for w, _ in a.stats_summary['words']}
        assert words == {'torta', 'frango', 'pão', 'queijo'}, words  # "de" is filler
        # Bars grow in instantly with "Menos animação".
        assert a.stats_channels.progress == 1.0

        # All time includes the old history without metrics.
        button(w, 'Todo o período').invoke()
        root.update()
        assert a.stats_summary['recipes'] == 4 and a.stats_summary['speech'] == 1
        assert ('Canal Antigo', 2) in a.stats_summary['channels']
        assert button(w, 'Todo o período').cget('style') == 'Primary.TButton'

        # Hovering a bar says what it is; clicking opens the search for it.
        chart = a.stats_channels
        chart._set_hover(0)
        label = chart.items[0][0]
        assert chart.hint.get() == f'{label}: 2 receitas. Clique para ver.', chart.hint.get()
        chart.on_click(label)
        root.update()
        assert a.search_dialog.winfo_exists() and a.search_query.get() == label
        a.search_dialog.destroy()

        # "Como calculamos?" explains the estimate.
        with patch.object(a, 'inform') as inform:
            button(w, 'Como calculamos?').invoke()
        assert 'para menos' in inform.call_args[0][1]

        # Switching to dark redraws the open window without errors.
        a.settings['theme'] = 'dark'
        a.style()
        root.update()
        assert w.cget('bg') == a.colors['bg']
        assert a.stats_channels.canvas.cget('bg') == a.colors['surface']

        # A period with nothing in it shows a calm empty state with a way out.
        (days / f'{a.iso}.json').unlink()
        a.rows = []
        a.stats_data = a.load_stats_days(a.home, a.iso, [])
        button(w, 'Esta semana').invoke()
        root.update()
        texts = labels(w)
        assert 'Nenhuma receita nesta semana ainda' in texts, texts
        button(w, 'Ver todo o período').invoke()
        root.update()
        assert a.stats_summary['recipes'] == 2
        w.destroy()

        # Nothing at all yet.
        (days / f'{old}.json').unlink()
        a.stats_window()
        wait_loaded(root, a)
        a.stats_choose('all')
        root.update()
        assert 'Ainda não há receitas por aqui' in labels(a.stats_dialog)
        a.stats_dialog.destroy()

        # Créditos in Configurações.
        a.settings_window('credits')
        root.update()
        texts = labels(a.settings_dialog)
        assert CREDIT in [x.text for x in descendants(a.settings_dialog) if isinstance(x, CreditLine)]
        assert f'Versão {__version__}' in texts and AI_NOTICE in texts, texts
        assert any('licença MIT' in t for t in texts)
        with patch('webbrowser.open', return_value=True) as browser:
            button(a.settings_dialog, 'Ver o código e a licença  ↗').invoke()
        assert browser.call_args[0][0].startswith('https://github.com/')
        a.settings_dialog.destroy()
        a.shutdown()
    print('ok')


if __name__ == '__main__':
    main()
