"""Concurrency, pause/resume, recoverable clearing, side-by-side and UI safety."""

import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.domain.parsing import parse_email
from receitas.ui.app import App


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        a.settings.update(workers=3, auto_generate=False)
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.rows = parse_email('\n'.join(f'https://youtu.be/{i:011d} (Receita {i})' for i in range(12)))[0]
        a.persist()
        a.refresh()
        a.load_editor(a.rows[0]['id'])
        root.update()

        def fetch(ids, key, **_):
            return {i: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos'} for i in ids}

        active = 0
        peak = 0
        lock = threading.Lock()
        entered = threading.Event()
        release = threading.Event()

        def ex(r, s, k):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
                if active == 3:
                    entered.set()
            if not release.wait(5):
                raise RuntimeError('test timeout')
            with lock:
                active -= 1
            return {
                'ingredients': '2 ovos',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'status': 'grounded',
                'note': 'Lista localizada.',
            }

        def wait_idle():
            deadline = time.monotonic() + 10
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            assert not a.busy

        original_ids = [r['id'] for r in a.rows]
        with patch('receitas.ui.workers.youtube', fetch), patch('receitas.ui.workers.extract', ex):
            a.process()
            assert entered.wait(4)
            a.pause()
            release.set()
            wait_idle()
            assert peak == 3 and sum(r['status'] == 'grounded' for r in a.rows) == 3
            assert sum(r['status'] == 'pending' for r in a.rows) == 9
            a.process()
            wait_idle()
            assert all(r['status'] == 'grounded' for r in a.rows)
        assert original_ids == [r['id'] for r in a.rows]
        root.update()
        assert a.source.winfo_ismapped() and a.ingredients.winfo_ismapped()
        assert a.source.winfo_rootx() < a.ingredients.winfo_rootx()
        # New list operation preserves real existing document and restores previous session.
        document = Path(d) / 'existing.docx'
        document.write_bytes(b'preserved')
        a.rows[0]['file'] = str(document)
        a.persist()
        a.input.insert('1.0', 'https://youtu.be/ABCDEFGHIJK')
        with patch('receitas.ui.app.messagebox.askyesno', return_value=False):
            a.clear_list()
        assert len(a.rows) == 12 and document.exists()
        with patch('receitas.ui.app.messagebox.askyesno', return_value=True):
            a.clear_list()
        assert not a.rows and not a.input.get('1.0', 'end-1c') and document.read_bytes() == b'preserved'
        a.close()
        root = tk.Tk()
        b = App(root, Path(d))
        root.update()
        assert not b.rows
        b.restore_list()
        root.update()
        assert len(b.rows) == 12 and b.input.get('1.0', 'end-1c') == 'https://youtu.be/ABCDEFGHIJK'
        assert b.rows[0]['file'] == str(document)
        b.close()
        print(
            'Parallel GUI: 3 concurrent, pause/resume, order, 12 completed, simultaneous review panes, clear/cancel/restore after restart OK'
        )


if __name__ == '__main__':
    main()
