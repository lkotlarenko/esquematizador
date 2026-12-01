"""Recipe cards: thumbnail, name, channel, a plain-language badge and the reason inline."""

import os
import tempfile
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageTk

from receitas.ui import assets, scrolling
from receitas.ui.theme import BADGE_ICONS

THUMB_URL = 'https://i.ytimg.com/vi/{}/mqdefault.jpg'


class ThumbnailCache:
    """Video thumbnails: downloaded, decoded and rounded in the background, never on the screen's thread.

    ``prepared`` returns a ready-to-show picture or None (and starts the work once); ``on_ready(vid)``
    is called from the background when a picture becomes available.
    """

    def __init__(self, folder, on_ready, enabled=True):
        self.folder = Path(folder)
        self.on_ready = on_ready
        self.ready = {}
        self.preparing = set()
        self.failed = set()
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix='miniatura')
        # Downloads happen only when allowed (Configurações → Aparência) and never in tests.
        self.enabled = enabled and not os.environ.get('ESQUEMATIZADOR_OFFLINE')

    def path(self, vid):
        return self.folder / f'{vid}.jpg'

    def prepared(self, vid, w, h, radius):
        key = (vid, w, h, radius)
        with self.lock:
            if key in self.ready:
                return self.ready[key]
            if key in self.preparing or vid in self.failed:
                return None
            self.preparing.add(key)
        try:
            self.pool.submit(self._prepare, key)
        except RuntimeError:  # shutting down
            with self.lock:
                self.preparing.discard(key)
        return None

    def _prepare(self, key):
        vid, w, h, radius = key
        image = None
        try:
            path = self.path(vid)
            if not path.is_file() and self.enabled:
                self._download(vid)
            if path.is_file():
                try:
                    with Image.open(path) as img:
                        img.load()
                        image = assets.thumbnail(img, w, h, radius)
                except OSError:
                    path.unlink(missing_ok=True)
        except Exception:
            image = None
        with self.lock:
            self.preparing.discard(key)
            if image is None:
                if self.enabled or not self.path(vid).is_file():
                    self.failed.add(vid)
            else:
                self.ready[key] = image
        if image is not None:
            self.on_ready(vid)

    def _download(self, vid):
        import requests

        tmp = None
        try:
            response = requests.get(THUMB_URL.format(vid), timeout=(5, 10))
            if response.ok and response.headers.get('content-type', '').startswith('image/'):
                self.folder.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=self.folder, suffix='.part')
                with os.fdopen(fd, 'wb') as out:
                    out.write(response.content)
                os.replace(tmp, self.path(vid))
                tmp = None
        except (OSError, requests.RequestException):
            pass
        finally:
            if tmp:
                Path(tmp).unlink(missing_ok=True)

    def clean_leftovers(self):
        if self.folder.is_dir():
            for part in self.folder.glob('*.part'):
                part.unlink(missing_ok=True)

    def shutdown(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


class RecipeCard(ttk.Frame):
    """One recipe in the list: thumbnail, name, channel, badge and a plain explanation."""

    def __init__(self, recipe_list, vid):
        super().__init__(recipe_list.inner, style='Card.TFrame', padding=recipe_list.app.space('lg'))
        self.list = recipe_list
        self.app = recipe_list.app
        self.vid = vid
        self.title_text = ''
        self.state_kind = ''
        self.selected = False
        self.hovered = False
        app = self.app
        self.columnconfigure(1, weight=1)
        self.thumb = ttk.Label(self, style='Card.TLabel')
        self.thumb.grid(row=0, column=0, rowspan=3, sticky='nw', padx=(0, app.px(14)))
        self.title = ttk.Label(self, style='CardTitle.TLabel', anchor='w', justify='left')
        self.title.grid(row=0, column=1, sticky='ew')
        self.channel = ttk.Label(self, style='CardSmall.TLabel', anchor='w')
        self.channel.grid(row=1, column=1, sticky='ew', pady=(app.px(1), app.px(6)))
        self.badge = ttk.Label(self, compound='left')
        self.badge.grid(row=2, column=1, sticky='w')
        self.reason = ttk.Label(self, style='CardSub.TLabel', anchor='w', justify='left')
        self.reason.grid(row=3, column=0, columnspan=2, sticky='ew', pady=(app.px(10), 0))
        for widget in (self, self.thumb, self.title, self.channel, self.badge, self.reason):
            widget.bind('<Button-1>', lambda e: self.list.click(self.vid), add='+')
            widget.bind('<Double-1>', lambda e: self.list.activate(self.vid), add='+')
            widget.bind('<Enter>', lambda e: self._set_hover(True), add='+')
            widget.bind('<Leave>', self._left, add='+')
        self.bind('<Configure>', self._wrap, add='+')

    def _wrap(self, event):
        width = max(120, event.width - self.app.px(32))
        if width == getattr(self, 'wrapped', None):
            return
        self.wrapped = width
        self.reason.configure(wraplength=width)
        self.title.configure(wraplength=max(100, width - self.app.px(126)))

    def show(self, title, channel, state, thumb):
        app = self.app
        shown = (title, channel, state, str(thumb), app._theme_generation)
        if shown == getattr(self, 'shown', None):
            return  # nothing changed: no reconfigure, no re-layout
        self.shown = shown
        c = app.colors
        self.title_text = title
        self.state_kind = state.kind
        self.title.configure(text=title)
        self.channel.configure(text=channel)
        tone = c['accent'] if state.kind == 'working' else c[f'{state.kind}_ink']
        self.badge.configure(
            text=' ' + state.label,
            style=f'Badge.{state.kind}.TLabel',
            image=app.icon(BADGE_ICONS[state.kind], 14, tone),
        )
        self.reason.configure(text=state.explanation)
        self.thumb.configure(image=thumb)

    def set_selected(self, selected):
        self.selected = selected
        self._restyle()

    def _left(self, _event=None):
        # Moving onto the title or thumbnail also "leaves" the card frame: check where the pointer is.
        try:
            under = self.winfo_containing(*self.winfo_pointerxy())
        except (tk.TclError, KeyError):
            under = None
        self._set_hover(under is not None and str(under).startswith(str(self)))

    def _set_hover(self, hovered):
        if hovered != self.hovered:
            self.hovered = hovered
            self._restyle()

    def _restyle(self):
        style = (
            'CardSelected.TFrame' if self.selected else 'CardHover.TFrame' if self.hovered else 'Card.TFrame'
        )
        if str(self.cget('style')) != style:
            self.configure(style=style)


class RecipeList(ttk.Frame):
    """A scrolling column of RecipeCards with a Treeview-like selection API."""

    def __init__(self, parent, app, on_select, on_activate):
        super().__init__(parent)
        self.app = app
        self.on_select = on_select
        self.on_activate = on_activate
        self.cards = {}
        self.order = []
        self.selected = None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, takefocus=1)
        self.scroll = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrollbar)
        self.scroll.pack(side='right', fill='y', padx=(self.app.px(4), 0))
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inner = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.window, width=e.width))
        scrolling.register(self.canvas, self.app.px(40))  # the app-wide wheel works from any card
        self.canvas.bind('<Up>', lambda e: self.step(-1))
        self.canvas.bind('<Down>', lambda e: self.step(1))
        self.canvas.bind('<Return>', lambda e: self.selected and self.activate(self.selected))
        self.recolor()

    def recolor(self):
        self.canvas.configure(bg=self.app.colors['bg'])

    def _scrollbar(self, first, last):
        # The bar always keeps its place: hiding it when the cards just fit would change the width,
        # re-wrap the cards and bring it back, over and over (see tests/gui_layout_settles.py).
        self.scroll.set(first, last)

    # --- Treeview-like API used by the window ----------------------------
    def get_children(self):
        return tuple(self.order)

    def exists(self, vid):
        return vid in self.cards

    def card(self, vid):
        return self.cards.get(vid)

    def _collapse(self, card, gap):
        """Replace a removed card by an empty space of its size that closes smoothly."""
        height = card.winfo_height() + gap
        spacer = ttk.Frame(self.inner, height=height, style=self.inner.cget('style') or 'TFrame')
        spacer.pack_propagate(False)
        spacer.pack(fill='x', before=card)
        card.destroy()
        self.app.motion.tween(
            height,
            0,
            180,
            lambda v: spacer.configure(height=max(1, int(v))),
            spacer.destroy,
            key=('gap', id(spacer)),
        )

    def selection_set(self, vid):
        """Select (and announce) a card, like a Treeview selection change."""
        self._mark(vid if vid in self.cards else None)
        self.on_select(self.selected)

    def selection_clear(self):
        self._mark(None)

    def _mark(self, vid):
        if self.selected in self.cards:
            self.cards[self.selected].set_selected(False)
        self.selected = vid
        if vid in self.cards:
            self.cards[vid].set_selected(True)

    def click(self, vid):
        self.canvas.focus_set()
        self.selection_set(vid)

    def activate(self, vid):
        if vid == self.selected:
            self.on_activate(vid)

    def step(self, offset):
        if not self.order:
            return 'break'
        index = self.order.index(self.selected) + offset if self.selected in self.order else 0
        target = self.order[max(0, min(len(self.order) - 1, index))]
        self.selection_set(target)
        self.see(target)
        return 'break'

    def see(self, vid):
        card = self.cards.get(vid)
        if not card:
            return
        self.update_idletasks()
        total = max(1, self.inner.winfo_height())
        top, bottom = card.winfo_y(), card.winfo_y() + card.winfo_height()
        first, last = self.canvas.yview()
        if top < first * total:
            self.canvas.yview_moveto(max(0, (top - 8) / total))
        elif bottom > last * total:
            self.canvas.yview_moveto(max(0, (bottom - self.canvas.winfo_height() + 8) / total))

    def sync(self, views):
        """``views``: list of (vid, title, channel, CardState, thumb) in display order."""
        wanted = [v[0] for v in views]
        gap = self.app.px(10)
        motion = getattr(self.app, 'motion', None)
        # A day full of recipes appears at once; a few new or removed ones move gently.
        gentle = motion is not None and bool(self.order) and abs(len(wanted) - len(self.order)) <= 6
        for vid in list(self.cards):
            if vid not in wanted:
                card = self.cards.pop(vid)
                if gentle and card.winfo_manager():
                    self._collapse(card, gap)
                else:
                    card.destroy()
                if self.selected == vid:
                    self.selected = None
        new = []
        for vid, title, channel, state, thumb in views:
            if vid not in self.cards:
                self.cards[vid] = RecipeCard(self, vid)
                new.append(vid)
            self.cards[vid].show(title, channel, state, thumb)
        if wanted != self.order:
            for card in self.cards.values():
                card.pack_forget()
            for vid in wanted:
                self.cards[vid].pack(fill='x', pady=(0, gap))
            self.order = wanted
            if gentle:
                for vid in new:
                    card = self.cards[vid]
                    # Slide into place from a little higher up (only its spacing changes).
                    motion.tween(
                        self.app.px(16),
                        0,
                        220,
                        lambda v, c=card: c.pack_configure(pady=(int(v), gap)) if c.winfo_exists() else None,
                        key=('card', vid),
                    )
        if self.selected in self.cards:
            self.cards[self.selected].set_selected(True)


def thumbnail_photo(app, cache, vid, size=(112, 63)):
    """Rounded thumbnail as a PhotoImage (placeholder while it is prepared in the background)."""
    w, h = app.px(size[0]), app.px(size[1])
    key = (vid, w, app._theme_generation)
    store = app.__dict__.setdefault('_thumb_photos', {})
    if key in store:
        return store[key]
    source = cache.prepared(vid, w, h, app.px(10)) if cache else None
    if source is None:
        ph_key = ('placeholder', w, app._theme_generation)
        if ph_key not in store:
            store[ph_key] = ImageTk.PhotoImage(
                assets.placeholder(w, h, app.px(10), app.colors['pale'], app.colors['accent']),
                master=app.root,
            )
        return store[ph_key]
    store[key] = ImageTk.PhotoImage(source, master=app.root)
    return store[key]
