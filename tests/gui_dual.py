"""Test settings migration, dark mode, direct video navigation and real two-stage calls."""

import json
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.storage.files import atomic_json
from receitas.ui.app import App
from tests.gui_polish import descendants


def main():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        atomic_json(
            path / 'settings.json',
            {'model': 'openai/gpt-oss-120b', 'workers': 3, 'auto_generate': False, 'font_size': 11},
        )
        root = tk.Tk()
        a = App(root, path)
        root.update()
        assert a.settings['cleanup_pass'] and a.settings['shuffle_ingredients']
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.settings_window()
        root.update()
        w = next(x for x in root.winfo_children() if isinstance(x, tk.Toplevel))
        tabs = next(x for x in descendants(w) if isinstance(x, tk.ttk.Notebook))
        assert [tabs.tab(t, 'text') for t in tabs.tabs()] == [
            'Rotina',
            'Documentos',
            'Aparência',
            'IA e revisão',
            'Google Drive',
            'Avançado',
        ]
        tabs.select(2)
        root.update()
        next(
            x for x in descendants(w) if isinstance(x, tk.ttk.Radiobutton) and 'Escuro' in x.cget('text')
        ).invoke()
        next(
            x
            for x in descendants(w)
            if isinstance(x, tk.ttk.Button) and x.cget('text') == 'Salvar configurações'
        ).invoke()
        root.update()
        assert (
            a.settings['theme'] == 'dark'
            and a.source.cget('background') == a.surface
            and a.palette[0] == '#241e27'
        )
        assert str(a.menu.cget('background')) == a.surface
        a.rows = parse_email('\n'.join(f'https://youtu.be/{i:011d} (Receita {i})' for i in range(6)))[0]
        a.refresh()
        a.tree.selection_set(a.rows[0]['id'])
        root.update()
        assert str(a.videobtn.cget('state')) == 'normal'
        with patch('receitas.ui.app.webbrowser.open') as browser:
            a.videobtn.invoke()
            browser.assert_called_once_with('https://www.youtube.com/watch?v=' + a.rows[0]['id'])
        events = []
        lock = threading.Lock()
        active = 0
        peak = 0

        def fetch(ids, key, **_):
            return {
                i: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos\n100 g de farinha'}
                for i in ids
            }

        def req(method, url, **kwargs):
            nonlocal active, peak
            body = kwargs['json']
            name = json.loads(body['messages'][1]['content'])['receita_alvo']
            model = body['model']
            with lock:
                active += 1
                peak = max(peak, active)
                events.append((name, model, 'start'))
            time.sleep(0.04)
            with lock:
                active -= 1
                events.append((name, model, 'end'))
            return {
                'choices': [
                    {
                        'finish_reason': 'stop',
                        'message': {
                            'content': json.dumps(
                                {
                                    'status': 'encontrada',
                                    'items': [
                                        {'line': 1, 'quote': '2 ovos'},
                                        {'line': 2, 'quote': '100 g de farinha'},
                                    ],
                                    'reason': '',
                                }
                            )
                        },
                    }
                ]
            }

        with patch('receitas.ui.workers.youtube', fetch), patch('receitas.services.groq.request', req):
            a.process()
            deadline = time.monotonic() + 10
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            assert not a.busy and len(events) == 24 and peak == 3
        assert all(r['status'] == 'grounded' for r in a.rows)
        for r in a.rows:
            assert [e[1:] for e in events if e[0] == r['name']] == [
                ('openai/gpt-oss-120b', 'start'),
                ('openai/gpt-oss-120b', 'end'),
                ('openai/gpt-oss-20b', 'start'),
                ('openai/gpt-oss-20b', 'end'),
            ]
        a.close()
        root = tk.Tk()
        a = App(root, path)
        root.update()
        assert a.settings['theme'] == 'dark' and len(a.rows) == 6
        a.close()
        print(
            'Dual GUI: settings migration, dark mode, video navigation, six recipes, bounded parallel two-stage pipeline and persisted history OK'
        )


if __name__ == '__main__':
    main()
