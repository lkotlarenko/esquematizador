"""Recipe cards: thumbnail, name, channel, a plain-language badge and the reason inline."""

import os
import tempfile
import threading
import time
import tkinter as tk
from collections import OrderedDict
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import ttk
from typing import Any

from PIL import Image, ImageTk

from receitas.ui import assets, scrolling
from receitas.ui.redraw import JUMP
from receitas.ui.state import AppState
from receitas.ui.theme import BADGE_ICONS

THUMB_URL = 'https://i.ytimg.com/vi/{}/mqdefault.jpg'

# What YouTube sends; nothing else is ever decoded, whatever a file says it is.
THUMBNAIL_FORMATS = ('JPEG', 'WEBP', 'PNG')
MAX_READY = 200  # decoded thumbnails kept in memory (a few screens' worth)
PRUNE_DAYS = 90  # thumbnails on disk unused this long are deleted at start-up
Key = tuple[str, int, int, int]  # video, width, height, corner radius


class ThumbnailCache:
    """Video thumbnails: downloaded, decoded and rounded in the background, never on the screen's thread.

    ``prepared`` returns a ready-to-show picture or None (and starts the work once); ``on_ready(vid)``
    is called from the background when a picture becomes available.
    """

    def __init__(self, folder: str | Path, on_ready: Callable[[str], object], enabled: bool = True) -> None:
        self.folder = Path(folder)
        self.on_ready = on_ready
        self.ready: OrderedDict[Key, Image.Image] = (
            OrderedDict()
        )  # most recently used last; at most MAX_READY pictures kept
        self.preparing: set[Key] = set()
        self.failed: set[str] = set()
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix='miniatura')
        # Downloads happen only when allowed (Configurações → Aparência) and never in tests.
        self.enabled = enabled and not os.environ.get('ESQUEMATIZADOR_OFFLINE')

    def path(self, vid: str) -> Path:
        return self.folder / f'{vid}.jpg'

    def prepared(self, vid: str, w: int, h: int, radius: int) -> Image.Image | None:
        key = (vid, w, h, radius)
        with self.lock:
            if key in self.ready:
                self.ready.move_to_end(key)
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

    def _prepare(self, key: Key) -> None:
        vid, w, h, radius = key
        image: Image.Image | None = None
        try:
            path = self.path(vid)
            if not path.is_file() and self.enabled:
                self._download(vid)
            if path.is_file():
                try:
                    os.utime(path)  # recently shown: kept by prune()
                    with Image.open(path, formats=THUMBNAIL_FORMATS) as img:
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
                while len(self.ready) > MAX_READY:
                    self.ready.popitem(last=False)  # the least recently shown picture
        if image is not None:
            self.on_ready(vid)

    def _download(self, vid: str) -> None:
        import requests

        tmp: str | None = None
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

    def clean_leftovers(self) -> None:
        """Remove unfinished downloads, then (in the background) thumbnails unused for months."""
        if self.folder.is_dir():
            for part in self.folder.glob('*.part'):
                part.unlink(missing_ok=True)
        try:
            self.pool.submit(self.prune, PRUNE_DAYS)
        except RuntimeError:
            pass

    def prune(self, days: int | None = None, now: float | None = None) -> int:
        """Delete thumbnails nobody looked at for ``days`` days (they come back when needed)."""
        limit = (now or time.time()) - (days or PRUNE_DAYS) * 86400
        removed = 0
        if self.folder.is_dir():
            for path in self.folder.glob('*.jpg'):
                try:
                    if path.stat().st_mtime < limit:
                        path.unlink()
                        removed += 1
                except OSError:
                    pass
        return removed

    def shutdown(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)


class RecipeCard(ttk.Frame):
    """One recipe in the list: thumbnail, name, channel, badge and a plain explanation."""

    def __init__(self, recipe_list: 'RecipeList', vid: str) -> None:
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

    def _wrap(self, event: Any) -> None:
        width = max(120, event.width - self.app.px(32))
        if width == getattr(self, 'wrapped', None):
            return
        self.wrapped = width
        self.reason.configure(wraplength=width)
        self.title.configure(wraplength=max(100, width - self.app.px(126)))

    def show(self, title: str, channel: str, state: Any, thumb: Any) -> None:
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
        tint = c['pale'] if state.kind == 'working' else c[f'{state.kind}_bg']
        self.badge.configure(
            text=' ' + state.label,
            style=f'Badge.{state.kind}.TLabel',
            image=app.icon(BADGE_ICONS[state.kind], 14, tone, background=tint),
        )
        self.reason.configure(text=state.explanation)
        self.thumb.configure(image=thumb)

    def set_selected(self, selected: bool) -> None:
        self.selected = selected
        self._restyle()

    def _left(self, _event: object = None) -> None:
        # Moving onto the title or thumbnail also "leaves" the card frame: check where the pointer is.
        try:
            under = self.winfo_containing(*self.winfo_pointerxy())
        except (tk.TclError, KeyError):
            under = None
        self._set_hover(under is not None and str(under).startswith(str(self)))

    def _set_hover(self, hovered: bool) -> None:
        if hovered != self.hovered:
            self.hovered = hovered
            self._restyle()

    def _restyle(self) -> None:
        style = (
            'CardSelected.TFrame' if self.selected else 'CardHover.TFrame' if self.hovered else 'Card.TFrame'
        )
        if str(self.cget('style')) != style:
            self.configure(style=style)


class RecipeList(ttk.Frame):
    """A scrolling column of RecipeCards with a Treeview-like selection API."""

    def __init__(
        self,
        parent: Any,
        app: AppState,
        on_select: Callable[[str | None], object],
        on_activate: Callable[[str], object],
    ) -> None:
        super().__init__(parent)
        self.app = app
        self.on_select = on_select
        self.on_activate = on_activate
        self.cards: dict[str, RecipeCard] = {}
        self.order: list[str] = []
        self.selected: str | None = None
        self.width_job: str | None = None
        self.window_width = 0
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, takefocus=1)
        self.scroll = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrollbar)
        self.scroll.pack(side='right', fill='y', padx=(self.app.px(4), 0))
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inner = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', self._resized)
        scrolling.register(self.canvas, self.app.px(40))  # the app-wide wheel works from any card
        self.canvas.bind('<Up>', lambda e: self.step(-1))
        self.canvas.bind('<Down>', lambda e: self.step(1))
        self.canvas.bind('<Return>', lambda e: self.activate(self.selected) if self.selected else None)
        self.recolor()

    def _resized(self, event: Any) -> None:
        # While the window is being dragged to another size, Windows sends a size change for every
        # pixel; each one re-wraps the text of every card, so the cards follow once it settles for a
        # moment. Maximising, or opening the review panel (the window itself keeps its size), is one
        # single step: they follow at once, together with everything else.
        window = self.winfo_toplevel().winfo_width()
        moved, self.window_width = abs(window - self.window_width), window
        at_once = moved >= JUMP or (moved == 0 and self.width_job is None)
        if self.width_job is not None:
            self.after_cancel(self.width_job)
            self.width_job = None
        width = int(event.width)
        if at_once:
            self._apply_width(width)
        else:
            self.width_job = self.after(120, lambda: self._apply_width(width))

    def _apply_width(self, width: int) -> None:
        self.width_job = None
        if int(self.canvas.itemcget(self.window, 'width') or 0) != width:
            self.canvas.itemconfigure(self.window, width=width)

    def recolor(self) -> None:
        self.canvas.configure(bg=self.app.colors['bg'])

    def _scrollbar(self, first: float | str, last: float | str) -> None:
        # The bar always keeps its place: hiding it when the cards just fit would change the width,
        # re-wrap the cards and bring it back, over and over (see tests/gui_layout_settles.py).
        self.scroll.set(first, last)

    # --- Treeview-like API used by the window ----------------------------
    def get_children(self) -> tuple[str, ...]:
        return tuple(self.order)

    def exists(self, vid: str) -> bool:
        return vid in self.cards

    def card(self, vid: str) -> RecipeCard | None:
        return self.cards.get(vid)

    def selection_set(self, vid: str | None) -> None:
        """Select (and announce) a card, like a Treeview selection change."""
        self._mark(vid if vid in self.cards else None)
        self.on_select(self.selected)

    def selection_clear(self, **_: Any) -> None:
        self._mark(None)

    def _mark(self, vid: str | None) -> None:
        if self.selected in self.cards:
            self.cards[self.selected].set_selected(False)
        self.selected = vid
        if vid in self.cards:
            self.cards[vid].set_selected(True)

    def click(self, vid: str) -> None:
        self.canvas.focus_set()
        self.selection_set(vid)

    def activate(self, vid: str) -> None:
        if vid == self.selected:
            self.on_activate(vid)

    def step(self, offset: int) -> str:
        if not self.order:
            return 'break'
        index = self.order.index(self.selected) + offset if self.selected in self.order else 0
        target = self.order[max(0, min(len(self.order) - 1, index))]
        self.selection_set(target)
        self.see(target)
        return 'break'

    def see(self, vid: str) -> None:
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

    def sync(self, views: list[tuple[str, str, str, Any, Any]]) -> None:
        """``views``: list of (vid, title, channel, CardState, thumb) in display order."""
        wanted = [v[0] for v in views]
        gap = self.app.px(10)
        # Cards appear and go at once. (Until 3.10 a few moved gently, but every frame re-laid out
        # the whole list, which Windows repaints card by card: it stuttered there.)
        for vid in list(self.cards):
            if vid not in wanted:
                self.cards.pop(vid).destroy()
                if self.selected == vid:
                    self.selected = None
        for vid, title, channel, state, thumb in views:
            if vid not in self.cards:
                self.cards[vid] = RecipeCard(self, vid)
            self.cards[vid].show(title, channel, state, thumb)
        kept = [vid for vid in self.order if vid in self.cards]
        if wanted[: len(kept)] == kept:
            # The usual case (recipes added at the end, or some removed): only the new cards are
            # packed; the others stay where they are instead of all being taken out and put back.
            for vid in wanted[len(kept) :]:
                self.cards[vid].pack(fill='x', pady=(0, gap))
        elif wanted != self.order:
            for card in self.cards.values():
                card.pack_forget()
            for vid in wanted:
                self.cards[vid].pack(fill='x', pady=(0, gap))
        self.order = wanted
        if self.selected in self.cards:
            self.cards[self.selected].set_selected(True)


def forget_thumbnails(app: Any, keep: Iterable[str]) -> None:
    """Let go of the pictures of recipes no longer in the list (after changing the day)."""
    keep = set(keep)
    store = app.__dict__.get('_thumb_photos', {})
    for key in [k for k in store if k[0] != 'placeholder' and k[0] not in keep]:
        del store[key]


def thumbnail_photo(
    app: AppState, cache: ThumbnailCache | None, vid: str, size: tuple[int, int] = (112, 63)
) -> ImageTk.PhotoImage:
    """Rounded thumbnail as a PhotoImage (placeholder while it is prepared in the background)."""
    w, h = app.px(size[0]), app.px(size[1])
    key = (vid, w, app._theme_generation)
    store: dict[tuple[Any, ...], ImageTk.PhotoImage] = app.__dict__.setdefault('_thumb_photos', {})
    if key in store:
        return store[key]
    if store and next(iter(store))[-1] != app._theme_generation:
        store.clear()  # made for an earlier theme or text size: never shown again
    source = cache.prepared(vid, w, h, app.px(10)) if cache else None
    if source is None:
        ph_key = ('placeholder', w, app._theme_generation)
        if ph_key not in store:
            store[ph_key] = ImageTk.PhotoImage(
                assets.flatten(
                    assets.placeholder(w, h, app.px(10), app.colors['pale'], app.colors['accent']),
                    app.colors['surface'],
                ),
                master=app.root,
            )
        return store[ph_key]
    # Opaque on the card's own colour: a plain copy when the list is painted (see assets.flatten).
    store[key] = ImageTk.PhotoImage(assets.flatten(source, app.colors['surface']), master=app.root)
    return store[key]
