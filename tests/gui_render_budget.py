"""Painting budget (3.10): scrolling, hovering, resizing and stepping through the guides never
regenerate pictures or set off layout cascades.

On a real Windows desktop every card is a group of native windows that are painted one by one;
anything extra per scroll step or per resize event shows up as a list that seems to draw itself.
This counts the work instead of timing it, so it means the same on every computer:

* no Pillow drawing and no new Tk pictures while the list scrolls, cards are hovered or the
  guides change step (everything comes from the per-theme caches);
* a quick spin of the mouse wheel moves the list once, by three lines per notch;
* a burst of size changes while the window is resized re-wraps each card's text once;
* removing and adding recipes doesn't take every card out and put it back.
"""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageTk

from receitas.domain.parsing import parse_email
from receitas.ui import assets, scrolling
from receitas.ui.app import App
from receitas.ui.cards import RecipeCard

N = 40


def settle(root, n=20):
    for _ in range(n):
        root.update()
        time.sleep(0.005)


class Counter:
    """Counts Pillow drawing (assets.*) and new Tk pictures while active."""

    def __init__(self):
        self.calls = []
        self.patches = []

    def __enter__(self):
        for name in (
            'rounded',
            'icon',
            'thumbnail',
            'placeholder',
            'flatten',
            'switch',
            'checkbox',
            'radio',
            'pill',
        ):
            original = getattr(assets, name)
            self.patches.append(
                patch.object(
                    assets,
                    name,
                    side_effect=lambda *a, _n=name, _o=original, **k: self.calls.append(_n) or _o(*a, **k),
                )
            )
        original_photo = ImageTk.PhotoImage.__init__

        def counted(photo, *a, **k):
            self.calls.append('PhotoImage')
            original_photo(photo, *a, **k)

        self.patches.append(patch.object(ImageTk.PhotoImage, '__init__', counted))
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


def main():
    with tempfile.TemporaryDirectory() as d:
        root = tk.Tk()
        a = App(root, Path(d))
        root.geometry('1180x780')
        a.settings.update(reduce_motion=False)
        ids = [f'{i:011d}' for i in range(N)]
        a.thumbs.folder.mkdir(parents=True, exist_ok=True)
        for vid in ids:
            Image.new('RGB', (320, 180), (200, 120, 90)).save(a.thumbs.path(vid), quality=80)
        rows = parse_email(
            '\n'.join(f'https://youtu.be/{v} (Receita {i} com um nome comprido)' for i, v in enumerate(ids))
        )[0]
        for i, r in enumerate(rows):
            kind = ('grounded', 'review', 'error')[i % 3]
            r.update(
                channel='Canal',
                ingredients='2 ovos',
                status=kind,
                extraction_status=kind,
                note='Lista localizada.',
            )
        a.rows = rows
        a.refresh()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            a.thumbs.preparing or len(getattr(a, '_thumb_photos', {})) < N
        ):
            settle(root, 2)
        settle(root, 30)
        canvas = a.recipes.canvas
        refreshes = a.refresh_count

        # 1. Scrolling the whole list and back, and hovering every card: no picture is made.
        with Counter() as count:
            for direction in (1, -1):
                for _ in range(30):
                    canvas.yview_scroll(direction * 3, 'units')
                    root.update()
            for card in a.recipes.cards.values():
                card._set_hover(True)
                card._set_hover(False)
            root.update()
        assert count.calls == [], f'pictures made while scrolling/hovering: {count.calls[:10]}'
        assert a.refresh_count == refreshes, 'scrolling must not redraw the cards'

        # 2. A quick spin of the wheel (10 notches before the window paints) moves the list once.
        canvas.yview_moveto(0)
        root.update()
        card = next(iter(a.recipes.cards.values()))
        moves = []
        original = canvas.yview_scroll
        with patch.object(
            canvas, 'yview_scroll', side_effect=lambda n, what: moves.append(n) or original(n, what)
        ):
            for _ in range(10):
                scrolling.wheel(SimpleNamespace(num=0, delta=-120, widget=card.title, x_root=0, y_root=0))
            root.update()
        assert moves == [10 * scrolling.LINES_PER_NOTCH], moves

        # 3. Resizing: a burst of size changes re-wraps each card's text once, after it settles.
        applied = []
        original_apply = a.recipes._apply_width
        with patch.object(a.recipes, '_apply_width', lambda w: applied.append(w) or original_apply(w)):
            # Sizes that fit any screen (a CI screen may be only 1024 wide, which would clamp them).
            root.geometry('980x700')
            settle(root, 30)
            applied.clear()
            # 20 size changes in a row, as Windows sends them while the window edge is dragged.
            height = canvas.winfo_height()
            for width in range(900, 860, -2):
                with patch.object(root, 'winfo_width', return_value=width + 78):
                    canvas.event_generate('<Configure>', width=width, height=height)
            settle(root, 30)
            assert applied == [862], applied
            # And a real resize still ends with the cards at the new width.
            root.geometry('960x700')
            settle(root, 40)
            assert int(canvas.itemcget(a.recipes.window, 'width')) == canvas.winfo_width()
        # Once when the size settles (a slow test machine may see a pause or two in the burst).
        assert 1 <= len(applied) <= 3, f'the cards were re-wrapped {len(applied)} times for 20 size changes'
        assert int(canvas.itemcget(a.recipes.window, 'width')) == canvas.winfo_width()

        # 4. Removing one recipe and adding one: the other cards stay packed where they are.
        repacks = []
        with patch.object(RecipeCard, 'pack_forget', lambda self: repacks.append(self)):
            a.rows = a.rows[:-1]
            a.refresh()
            a.rows = a.rows + parse_email('https://youtu.be/Zzz123xyz_9 (Nova)')[0]
            a.refresh()
        assert repacks == [], f'{len(repacks)} cards taken out and put back'

        # The pictures of a theme stay small (a button's was 240 px tall: 72 MB in all before 3.25), and
        # the fonts stay open, so a menu's rows don't each open one again.
        pixels = sum(p.width() * p.height() for p in a._theme_images)
        assert pixels < 4_500_000 * a.px(100) / 100, f'{pixels:,} pixels of theme pictures'
        assert all(keeper.winfo_exists() for keeper in a._font_keepers)

        # 5. The guides: stepping through "Como usar" and the welcome guide makes no pictures.
        a.help()
        settle(root, 20)
        with Counter() as count:
            for _ in range(8):
                a.guide_dialog.event_generate('<Right>')
                root.update()
            for _ in range(8):
                a.guide_dialog.event_generate('<Left>')
                root.update()
        assert count.calls == [], f'pictures made while stepping the guide: {count.calls[:10]}'
        a.guide_dialog.destroy()
        a.onboarding()
        settle(root, 20)
        wizard = a.setup_wizard
        wizard.author.set('Pessoa Exemplo')
        for _ in range(3):  # first visit to each step may draw its pictures once
            wizard.move(1)
            root.update()
        for _ in range(3):
            wizard.move(-1)
            root.update()
        with Counter() as count:
            for d in (1, 1, 1, -1, -1, -1):
                wizard.move(d)
                root.update()
        assert count.calls == [], f'pictures made while revisiting wizard steps: {count.calls[:10]}'
        wizard.w.destroy()
        settle(root, 5)
        a.shutdown()
    print('Render budget: scroll, hover, wheel bursts, resize, list changes and guides make no extra work OK')


if __name__ == '__main__':
    main()
