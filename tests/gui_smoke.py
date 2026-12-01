"""Offline integration smoke test. Run with a display or xvfb-run -a python -m tests.gui_smoke."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d) / 'state')
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.settings['output'] = str(Path(d) / 'output')
        drive = Path(d) / 'drive'
        drive.mkdir()
        a.settings.update(drive_mode='sync', sync_path=str(drive), auto_upload=True)
        a.input.insert(
            '1.0',
            'https://youtu.be/Abc123xyz_0 (Bolo de limão fofinho)\nhttps://youtu.be/Def456uvw-1 (Molho para churrasco)',
        )
        a.add()
        root.update()

        def fetch(ids, key, **_):
            return {
                i: {
                    'title': 'Receita',
                    'channelTitle': 'Canal de exemplo',
                    'description': 'Ingredientes:\n2 ovos\n1 xícara de farinha',
                }
                for i in ids
            }

        def ex(r, s, k):
            return {
                'ingredients': '2 ovos\n1 xícara de farinha',
                'evidence': [
                    {'line': 2, 'quote': '2 ovos', 'pos': 0},
                    {'line': 3, 'quote': '1 xícara de farinha', 'pos': 0},
                ],
                'status': 'grounded',
                'note': 'Lista localizada.',
            }

        def wait():
            deadline = time.monotonic() + 10
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.02)
            assert not a.busy, 'timed out'

        with (
            patch('receitas.ui.workers.search.youtube', fetch),
            patch('receitas.services.pipeline.extract', ex),
        ):
            a.process()
            wait()
        assert all(r['status'] == 'grounded' for r in a.rows)
        a.recipes.selection_set(a.rows[0]['id'])
        root.update()
        a.approve()
        root.update()
        assert a.rows[0]['approved']
        a.approve()
        root.update()
        assert a.rows[1]['approved']
        a.export()
        wait()
        assert all(Path(r['file']).is_file() and Path(r['uploaded']).is_file() for r in a.rows)
        a.settings_window()
        root.update()
        a.close()
        root = tk.Tk()
        b = App(root, Path(d) / 'state')
        root.update()
        assert len(b.rows) == 2 and all(r['status'] == 'uploaded' for r in b.rows)
        b.close()
        print(
            'GUI smoke: parse, mocked extraction, approve, export, automatic local sync, settings, restart OK'
        )


if __name__ == '__main__':
    main()
