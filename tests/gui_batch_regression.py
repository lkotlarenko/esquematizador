"""Regression: actual pasted batch, high-DPI row visibility, safe startup clear."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App
from tests.helpers import patch_ui_writes


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        patch('receitas.ui.app.messagebox.showwarning'),
        patch('receitas.ui.app.messagebox.showerror'),
    ):
        home = Path(d) / 'state'
        output = Path(d) / 'docs'
        root = tk.Tk()
        root.tk.call('tk', 'scaling', 2.0)
        a = App(root, home)
        a.settings.update(font_size=16, auto_generate=True, output=str(output), workers=3, drive_mode='off')
        a.style()
        a.keys = {'YOUTUBE_API_KEY': 'mock', 'GROQ_API_KEY': 'mock'}
        a.update_mode()
        root.geometry('850x580')
        root.update()
        ids = [f'{i:011d}' for i in range(12)]
        lines = [
            f'https://www.youtube.com/watch?v={v} (Receita {i})'
            if i % 2
            else f'https://youtu.be/{v} (Receita {i})'
            for i, v in enumerate(ids)
        ]
        a.input.insert('1.0', 'Bom dia!\n' + '\n'.join(lines) + '\n' + lines[0])
        called = []
        seen = []

        def fetch(videos, key, **_):
            called.append(list(videos))
            return {v: {'title': 'Receita', 'channelTitle': 'Canal', 'description': '2 ovos'} for v in videos}

        def extract(r, s, k):
            seen.append(r['id'])
            time.sleep(0.04)
            return {
                'ingredients': '2 ovos',
                'status': 'grounded',
                'evidence': [{'line': 1, 'quote': '2 ovos', 'pos': 0}],
                'note': '',
            }

        with (
            patch('receitas.ui.workers.youtube', side_effect=fetch),
            patch('receitas.ui.workers.extract', side_effect=extract),
        ):
            a.process()
            root.update()
            assert a.tree.get_children() == tuple(ids)
            assert a.tree.winfo_viewable() and a.tree.bbox(ids[0]) and a.tree.bbox(ids[1]), (
                'multiple rows must actually be visible'
            )
            deadline = time.monotonic() + 20
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            root.update()
            assert not a.busy
        assert called == [ids] and sorted(seen) == sorted(ids)
        assert len(a.rows) == 12 and a.tree.get_children() == tuple(ids)
        assert len(list(output.rglob('*.docx'))) == 12 and all(Path(r['file']).is_file() for r in a.rows)
        original_files = {Path(r['file']): Path(r['file']).read_bytes() for r in a.rows}
        for scale in (1.33, 1.75, 2.0, 2.5):
            root.tk.call('tk', 'scaling', scale)
            for font in (11, 16):
                a.settings['font_size'] = font
                a.style()
                root.geometry('851x581')
                root.update()
                root.geometry('850x580')
                root.update()
                a.tree.yview_moveto(0)
                root.update_idletasks()
                assert a.tree.winfo_viewable() and a.tree.bbox(ids[0]) and a.tree.bbox(ids[1]), (scale, font)
                assert a.videobtn.winfo_viewable() and a.clearbtn.winfo_viewable()
                assert a.videobtn.winfo_rootx() < a.clearbtn.winfo_rootx()
                a.tree.see(ids[-1])
                root.update()
                assert a.tree.bbox(ids[-1])
                a.tree.selection_set(ids[-1])
                root.update()
                assert a.current == ids[-1]
        a.close()
        root = tk.Tk()
        b = App(root, home)
        root.update()
        with patch('receitas.ui.app.messagebox.askyesno', return_value=False) as ask:
            b.offer_startup_clear()
            assert ask.call_count == 1 and ask.call_args.kwargs['default'] == 'no'
            assert len(b.rows) == 12
        with (
            patch('receitas.ui.app.messagebox.askyesno', return_value=True),
            patch_ui_writes(side_effect=PermissionError),
        ):
            b.offer_startup_clear()
            assert len(b.rows) == 12
        with patch('receitas.ui.app.messagebox.askyesno', return_value=True) as ask:
            b.offer_startup_clear()
            assert ask.call_count == 1
            assert not b.rows and not b.tree.get_children()
        assert all(p.read_bytes() == data for p, data in original_files.items())
        b.close()
        root = tk.Tk()
        c = App(root, home)
        root.update()
        with patch('receitas.ui.app.messagebox.askyesno') as ask:
            c.offer_startup_clear()
            ask.assert_not_called()
        c.restore_list()
        root.update()
        assert len(c.rows) == 12
        assert all(Path(r['file']).is_file() for r in c.rows)
        with patch('receitas.ui.app.messagebox.askyesno', return_value=True):
            c.clear_list()
        assert list((home / 'cleared-archive').rglob('*.json'))
        c.input.insert('1.0', lines[0])
        c.close()
        root = tk.Tk()
        e = App(root, home)
        root.update()
        with patch('receitas.ui.app.messagebox.askyesno', return_value=True) as ask:
            e.offer_startup_clear()
            assert ask.call_count == 1
            assert not e.input.get('1.0', 'end-1c')
        assert all(p.read_bytes() == data for p, data in original_files.items())
        e.close()
        print(
            'Batch regression: paste 12+duplicate, all 12 extracted/exported, 8 DPI/font combinations, scroll/select, startup keep/clear/draft-only, failure safety and restore OK'
        )


if __name__ == '__main__':
    main()
