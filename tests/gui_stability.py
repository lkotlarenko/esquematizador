"""Fault injection with the real Tk application and filesystem."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.services.http import ServiceError
from receitas.ui.app import App
from tests.helpers import patch_ui_writes


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        patch('receitas.ui.feedback.show_error'),
        patch('receitas.ui.feedback.show_error'),
    ):
        home = Path(d)
        (home / 'settings.json').write_text('{broken')
        root = tk.Tk()
        a = App(root, home)
        root.update()
        assert list(home.glob('*.danificado-*'))
        a.input.insert('1.0', 'https://youtu.be/abcdefghijk (Bolo)')
        a.close()
        root = tk.Tk()
        a = App(root, home)
        root.update()
        assert 'abcdefghijk' in a.input.get('1.0', 'end')
        with patch_ui_writes(side_effect=PermissionError):
            assert not a.add()
            assert not a.rows
            assert 'abcdefghijk' in a.input.get('1.0', 'end')
        a.add()
        root.update()
        r = a.rows[0]
        r.update(
            ingredients='2 ovos',
            channel='Canal',
            approved=True,
            status='approved',
            extraction_status='grounded',
        )
        a.persist()
        a.load_editor(r['id'])
        a.ingredients.insert('end', '\n1 limão')
        root.update()
        with patch_ui_writes(side_effect=PermissionError):
            assert not a.save_review()
            assert r['ingredients'] == '2 ovos'
            assert 'limão' in a.ingredients.get('1.0', 'end')
        a.load_editor(r['id'])
        a.keys = {'GROQ_API_KEY': 'mock', 'YOUTUBE_API_KEY': 'mock'}

        def wait():
            deadline = time.monotonic() + 8
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.02)
            root.update()
            assert not a.busy

        with (
            patch('receitas.ui.feedback.ask', return_value=True),
            patch(
                'receitas.ui.workers.search.youtube',
                return_value={r['id']: {'description': '2 ovos', 'title': 'Bolo', 'channelTitle': 'Canal'}},
            ),
            patch('receitas.services.pipeline.extract', side_effect=ServiceError('slow')),
        ):
            a.retry()
            wait()
        assert r['ingredients'] == '2 ovos' and r['approved'] and r['status'] == 'error'
        with (
            patch(
                'receitas.ui.workers.search.youtube',
                return_value={r['id']: {'description': '2 ovos', 'title': 'Bolo', 'channelTitle': 'Canal'}},
            ),
            patch(
                'receitas.services.pipeline.extract',
                return_value={'ingredients': '2 ovos', 'evidence': [], 'status': 'grounded', 'note': ''},
            ),
            patch_ui_writes(side_effect=OSError),
        ):
            a.process()
            wait()
            assert a.history_unsaved and a.progress_failed
        a.save_history()
        assert not a.history_unsaved
        a.close()
        print(
            'Stability GUI: corrupted settings recovery, draft restart, add/edit rollback, retry preservation, disk failure and recovery OK'
        )


if __name__ == '__main__':
    main()
