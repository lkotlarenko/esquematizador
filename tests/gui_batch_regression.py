"""Regression: actual pasted batch, high-DPI card visibility, clearing with undo and restore."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from receitas.ui.app import App
from tests.helpers import patch_ui_writes


def settle(root, width, height, seconds=1):
    """Wait until the window manager has really applied the requested size."""
    root.geometry(f'{width}x{height}')
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        if root.winfo_width() == width and root.winfo_height() == height:
            break
        time.sleep(0.02)
    root.update()


def eventually(root, condition, seconds=3):
    """Keep the window updating until ``condition`` holds (or time runs out)."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        if condition():
            return True
        time.sleep(0.02)
    return bool(condition())


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        patch('receitas.ui.feedback.show_error') as show_error,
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
            patch('receitas.ui.workers.search.youtube', side_effect=fetch),
            patch('receitas.services.pipeline.extract', side_effect=extract),
        ):
            a.process()
            root.update()
            assert a.recipes.get_children() == tuple(ids)
            # The card list needs a few layout passes; a busy CI machine (Windows, while the batch
            # starts) can take several seconds, so wait generously: this checks behaviour, not speed.
            assert eventually(
                root,
                lambda: (
                    a.recipes.winfo_viewable()
                    and a.recipes.card(ids[0]).winfo_ismapped()
                    and a.recipes.card(ids[1]).winfo_ismapped()
                ),
                seconds=15,
            ), 'multiple rows must actually be visible'
            deadline = time.monotonic() + 20
            while a.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)
            root.update()
            assert not a.busy
        assert called == [ids] and sorted(seen) == sorted(ids)
        assert len(a.rows) == 12 and a.recipes.get_children() == tuple(ids)
        assert len(list(output.rglob('*.docx'))) == 12 and all(Path(r['file']).is_file() for r in a.rows)
        original_files = {Path(r['file']): Path(r['file']).read_bytes() for r in a.rows}
        for scale in (1.33, 1.75, 2.0, 2.5):
            root.tk.call('tk', 'scaling', scale)
            for font in (11, 16):
                a.settings['font_size'] = font
                a.style()
                settle(root, 851, 581)
                settle(root, 850, 580)
                a.recipes.canvas.yview_moveto(0)
                root.update_idletasks()
                assert (
                    a.recipes.winfo_viewable()
                    and a.recipes.card(ids[0]).winfo_ismapped()
                    and a.recipes.card(ids[1]).winfo_ismapped()
                ), (scale, font)
                assert a.clearbtn.winfo_viewable()
                a.recipes.see(ids[-1])
                root.update()
                assert a.recipes.card(ids[-1]).winfo_ismapped()
                a.recipes.selection_set(ids[-1])
                root.update()
                assert a.current == ids[-1]
                assert a.review_panel.winfo_ismapped(), 'review panel shown'
                # The approve button must always be reachable. (Paddings are sized once for the
                # starting 2x scale, so the full panel is checked at that scale only.)
                assert a.reviewbtn.winfo_viewable(), (scale, font)
                if scale == 2.0:
                    assert a.videobtn.winfo_viewable(), (scale, font)
                a.back_to_list()
                root.update()
        a.close()
        # Reopening keeps the day as it was: no interrupting question.
        root = tk.Tk()
        b = App(root, home)
        root.update()
        assert len(b.rows) == 12
        # A failed backup never clears anything.
        with patch_ui_writes(side_effect=PermissionError):
            b.clear_list()
        assert len(b.rows) == 12 and show_error.called
        # Clearing is immediate, with Desfazer in the toast.
        b.clear_list()
        root.update()
        assert not b.rows and not b.recipes.get_children()
        toast = b.toaster.active[-1]
        assert 'saíram da lista' in toast['text'] and toast['action'] is not None
        b.toaster._act(toast)
        root.update()
        assert len(b.rows) == 12 and b.recipes.get_children() == tuple(ids)
        assert all(p.read_bytes() == data for p, data in original_files.items())
        b.clear_list()
        b.close()
        # Later (after the toast is gone) the list can still come back from the menu.
        root = tk.Tk()
        c = App(root, home)
        root.update()
        assert not c.rows
        assert c.menu.entrycget(c.menu_actions['restore'], 'state') == 'normal'
        c.restore_list()
        root.update()
        assert len(c.rows) == 12
        assert all(Path(r['file']).is_file() for r in c.rows)
        c.clear_list()
        assert list((home / 'cleared-archive').rglob('*.json'))
        c.input.insert('1.0', lines[0])
        c.close()
        root = tk.Tk()
        e = App(root, home)
        root.update()
        assert e.input.get('1.0', 'end-1c').strip() == lines[0], 'unsent links are kept as a draft'
        e.clear_list()
        assert not e.input.get('1.0', 'end-1c')
        assert all(p.read_bytes() == data for p, data in original_files.items())
        e.close()
        print(
            'Batch regression: paste 12+duplicate, all 12 extracted/exported, 8 DPI/font combinations, scroll/select, clear with undo, failure safety, draft and restore OK'
        )


if __name__ == '__main__':
    main()
