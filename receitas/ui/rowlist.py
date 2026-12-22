"""A roomy list of rows (like a Listbox, but with comfortable spacing, hover and drag).

It offers the small part of the Listbox API the editor uses: ``insert``, ``delete``, ``size``,
``selection_set``, ``selection_clear``, ``curselection``, ``nearest``, ``see`` and the
``<<ListboxSelect>>`` event. It always shows at least ``rows`` rows and scrolls with the wheel.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from receitas.ui import scrolling
from receitas.ui.textfit import fit_text

if TYPE_CHECKING:
    from receitas.ui.app import App


class _Row(tk.Frame):
    """One line of the list: the drag grip (when the rows can be dragged) and the name."""

    grip: tk.Label | None
    label: tk.Label
    painted: tuple[str, str, str] | None = None


class RowList(ttk.Frame):
    """A list with the Listbox calls the editor uses, drawn as rounded rows that can be dragged."""

    ROW = 36

    _see_later: str | None = None
    _see_index: int = 0

    def __init__(
        self,
        parent: tk.Misc,
        app: App,
        rows: int = 7,
        on_drag: Callable[..., Any] | None = None,
        row: int = ROW,
        parent_style: str = 'Surface.TFrame',
    ) -> None:
        super().__init__(parent, style=parent_style)
        self.app = app
        self.on_drag = on_drag
        self.row = app.px(row)  # the height of a row
        self.items: list[str] = []
        self.rows: list[_Row] = []
        self.selected: int | None = None
        self.hover: int | None = None
        self.box = app.card(self, 'Field.TFrame', padding=4)
        self.box.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(
            self.box,
            highlightthickness=0,
            borderwidth=0,
            height=self.row * rows,
            bg=app.colors['field'],
            takefocus=1,
        )
        self.bar = ttk.Scrollbar(
            self.box, orient='vertical', command=self.canvas.yview, style='Field.Vertical.TScrollbar'
        )
        self.canvas.configure(yscrollcommand=self._bar)
        self.bar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inner = tk.Frame(self.canvas, bg=app.colors['field'])
        self.item = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.item, width=e.width))
        self.canvas.bind('<Configure>', self._fit, add='+')
        scrolling.register(self.canvas, self.row)
        self.canvas.bind('<Up>', lambda e: self._key(-1))
        self.canvas.bind('<Down>', lambda e: self._key(1))

    # --- Listbox-like API -------------------------------------------------------------
    def size(self) -> int:  # type: ignore[override]  # Listbox's size(), not the grid's
        """How many rows the list has."""
        return len(self.items)

    def insert(self, index: int | str, text: str) -> None:
        """Add a row at ``index`` (or ``'end'``)."""
        at = len(self.items) if index == 'end' else int(index)
        self.items.insert(at, text)
        self._rebuild()

    def delete(self, first: int, last: int | str | None = None) -> None:
        """Remove one row, a range, or everything (``0, 'end'``)."""
        if first == 0 and last == 'end':
            self.items = []
        else:
            end = first if last is None else (len(self.items) - 1 if last == 'end' else int(last))
            del self.items[first : end + 1]
        if self.selected is not None and self.selected >= len(self.items):
            self.selected = None
        self._rebuild()

    def set_items(self, texts: list[str]) -> None:
        """Show exactly these rows, reusing the ones on screen (only changed texts are redrawn).

        Clearing the list and adding the rows back one by one destroyed and rebuilt every row on
        each click, which Windows painted row by row.
        """
        texts = list(texts)
        if texts == self.items:
            return
        self.items = texts
        if self.selected is not None and self.selected >= len(self.items):
            self.selected = None
        self._rebuild()

    def set_item(self, index: int, text: str) -> None:
        """Change the text of one row in place."""
        if 0 <= index < len(self.items) and self.items[index] != text:
            self.items[index] = text
            self._fit()

    def get(self, index: int) -> str:
        """The text of one row."""
        return self.items[index]

    def selection_set(self, index: int) -> None:
        """Select one row (an index out of range clears the selection)."""
        self.selected = index if 0 <= index < len(self.items) else None
        self._paint()

    def selection_clear(self, first: int = 0, last: str | None = None) -> None:  # type: ignore[override]
        """Clear the selection."""
        self.selected = None
        self._paint()

    def curselection(self) -> tuple[int, ...]:
        """The selected index in a tuple, or an empty tuple."""
        return () if self.selected is None else (self.selected,)

    def nearest(self, y: int) -> int:
        """Row at ``y`` pixels from the top of the visible list."""
        if not self.items:
            return -1
        top = self.canvas.canvasy(0)
        index = int((top + y) // self.row)
        return max(0, min(len(self.items) - 1, index))

    def _see_when_ready(self) -> None:
        self._see_later = None
        if self.canvas.winfo_exists() and self.canvas.winfo_height() > 1:
            self.see(self._see_index)

    def see(self, index: int) -> None:
        """Scroll so the row is visible."""
        if not 0 <= index < len(self.items):
            return
        if self.canvas.winfo_height() <= 1:
            # Not laid out yet (the window is still being built): scroll once it is, instead of
            # forcing the whole window to lay itself out right now.
            if not getattr(self, '_see_later', None):
                self._see_later = self.canvas.after_idle(self._see_when_ready)
            self._see_index = index
            return
        row = self.row
        total = max(row * len(self.items), 1)
        view_top = self.canvas.canvasy(0)
        view_height = self.canvas.winfo_height()
        top, bottom = index * row, (index + 1) * row
        if top < view_top:
            self.canvas.yview_moveto(top / total)
        elif bottom > view_top + view_height:
            self.canvas.yview_moveto(max(0, bottom - view_height) / total)

    # --- drawing ----------------------------------------------------------------------
    def _bar(self, first: float | str, last: float | str) -> None:
        # The bar always keeps its place: hiding it when the content just fits would change the width,
        # re-wrap the text and show it again, over and over.
        self.bar.set(first, last)

    def _rebuild(self) -> None:
        px, c = self.app.px, self.app.colors
        while len(self.rows) > len(self.items):
            self.rows.pop().destroy()
        while len(self.rows) < len(self.items):
            i = len(self.rows)
            row = _Row(self.inner, height=self.row, bg=c['field'], cursor='hand2')
            row.pack_propagate(False)
            row.pack(fill='x')
            grip = None
            if self.on_drag is not None:  # the dots promise the row can be dragged
                grip = tk.Label(row, image=self.app.icon('grip', 16, c['muted']))
                grip.pack(side='left', padx=(px(6), px(4)))
            label = tk.Label(row, anchor='w', font=self.app.bodyfont, justify='left')
            label.pack(side='left', fill='x', expand=True, padx=(0 if grip else px(10), px(8)))
            for widget in filter(None, (row, grip, label)):
                widget.bind('<Button-1>', partial(self._row_event, self._click, i), add='+')
                widget.bind('<B1-Motion>', self._motion, add='+')
                widget.bind('<Enter>', partial(self._row_event, self._hover, i), add='+')
                widget.bind('<Leave>', lambda e: self._hover(None), add='+')
                widget.bind('<Double-Button-1>', lambda e: self.event_generate('<<RowActivate>>'), add='+')
            row.grip, row.label = grip, label
            self.rows.append(row)
        self._fit()
        self._paint()

    def _fit(self, _event: tk.Event | None = None) -> None:
        """Long names end in "…" instead of being cut in the middle of a word."""
        room = self.canvas.winfo_width() - self.app.px(48 if self.on_drag else 22)
        for row, text in zip(self.rows, self.items, strict=True):
            shown = fit_text(text, self.app.bodyfont, room) if room > 40 else text
            if row.label.cget('text') != shown:
                row.label.configure(text=shown)

    def _paint(self) -> None:
        c = self.app.colors
        for i, row in enumerate(self.rows):
            if i == self.selected:
                bg, fg = c['select'], c['ink']
            elif i == self.hover:
                bg, fg = c['hover'], c['ink']
            else:
                bg, fg = c['field'], c['ink']
            colours = (bg, fg, c['muted'])
            if getattr(row, 'painted', None) == colours:
                continue  # unchanged rows aren't touched (a click repaints two rows, not all)
            row.painted = colours
            row.configure(bg=bg)
            row.label.configure(bg=bg, fg=fg)
            if row.grip is not None:
                row.grip.configure(bg=bg, image=self.app.icon('grip', 16, c['muted']))

    def restyle(self) -> None:
        """Take the colours of the current theme."""
        c = self.app.colors
        self.canvas.configure(bg=c['field'])
        self.inner.configure(bg=c['field'])
        self._paint()

    # --- events -----------------------------------------------------------------------
    def _click(self, index: int) -> None:
        self.canvas.focus_set()
        if index != self.selected:
            self.selection_set(index)
            self.event_generate('<<ListboxSelect>>')

    @staticmethod
    def _row_event(action: Callable[[int], None], index: int, _event: tk.Event) -> None:
        action(index)

    def _hover(self, index: int | None) -> None:
        if index != self.hover:
            self.hover = index
            self._paint()

    def _motion(self, event: tk.Event) -> None:
        if self.on_drag is None:
            return
        y = event.y_root - self.canvas.winfo_rooty()
        self.on_drag(self.nearest(y))

    def _key(self, step: int) -> str:
        if not self.items:
            return 'break'
        index = 0 if self.selected is None else max(0, min(len(self.items) - 1, self.selected + step))
        self._click(index)
        self.see(index)
        return 'break'
