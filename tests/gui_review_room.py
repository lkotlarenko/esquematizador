"""3.23: on a 1024×768 or 1366×768 screen, at any text size, the review panel's ingredients box keeps
comfortable room, even for a recipe with no list (the note and the three ways forward shown),
and the note never cuts its "Entender o problema" button."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

from receitas.domain.parsing import parse_email
from receitas.ui.app import App
from receitas.ui.layout.content import TIGHT_ROOM

# Each screen's usable window (taskbar and title bar taken off), at the text sizes she can choose.
SIZES = ((1024, 708), (1366, 728))
FONTS = (12, 14, 16)
LINES = 5  # at least five lines of ingredients, in the box's own letters


def settle(root, seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        r = parse_email('https://youtu.be/abcdefghijk')[0][0]
        r.update(
            status='review',
            extraction_status='review',
            channel='Canal de Exemplo',
            name='Bolo de cenoura com cobertura de chocolate',
            description='Uma linha da descrição\n' * 30,
            issues=['youtube_blocked'],
            note='A descrição não tem a lista.',
        )
        a.rows.append(r)
        a.refresh()
        for width, height in SIZES:
            for size in FONTS:
                a.settings['font_size'] = size
                a.style()
                a.refit_layout()
                root.geometry(f'{width}x{height}+0+0')
                settle(root)
                a.select_row(r['id'])
                settle(root, 0.6)
                room = a.ingredients.winfo_height()
                where = f'{width}x{height} at {size} pt'
                assert a.ingredients.winfo_ismapped(), where
                line = tkfont.Font(font=a.ingredients.cget('font')).metrics('linespace')
                assert room >= LINES * line, (where, room, line, a.compact_layout, a.tight_review)
                assert a.videobtn.winfo_ismapped(), where
                # The ways forward and the main button stay visible too.
                assert a.recovery.winfo_ismapped(), where
                # "Entender o problema" is never cut off by the note beside it (larger text: wider).
                button, box = a.detailsbtn, a.notebox
                assert button.winfo_ismapped(), where
                assert button.winfo_width() >= button.winfo_reqwidth(), (where, 'the note button is cut')
                assert button.winfo_rootx() + button.winfo_width() <= box.winfo_rootx() + box.winfo_width(), (
                    where
                )
                assert a.reviewbtn.winfo_ismapped(), where
                bottom = a.reviewbtn.winfo_rooty() + a.reviewbtn.winfo_height()
                assert bottom <= root.winfo_rooty() + root.winfo_height(), (
                    where,
                    'the main button is cut off',
                )
        # Back to the usual text size on a roomy window: the usual spacing comes back.
        a.settings['font_size'] = 12
        a.style()
        a.refit_layout()
        root.geometry('1366x860+0+0')
        settle(root, 0.6)
        roomy = root.winfo_height() >= a.px(TIGHT_ROOM)  # a small test screen may not fit 860 lines
        assert a.tight_review == (not roomy), (root.winfo_height(), a.tight_review)
        assert bool(a.review_meta.winfo_manager()) == roomy, 'the channel row comes back'
        a.close()
    print('gui_review_room ok')


if __name__ == '__main__':
    main()
