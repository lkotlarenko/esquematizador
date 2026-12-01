"""A roomy list of rows (like a Listbox, but with comfortable spacing, hover and drag).

It offers the small part of the Listbox API the editor uses: ``insert``, ``delete``, ``size``,
``selection_set``, ``selection_clear``, ``curselection``, ``nearest``, ``see`` and the
``<<ListboxSelect>>`` event. It always shows at least ``rows`` rows and scrolls with the wheel.
"""

import tkinter as tk
from tkinter import ttk

from receitas.ui import scrolling


class RowList(ttk.Frame):
    ROW = 36

    def __init__(self, parent, app, rows=7, on_drag=None):
        super().__init__(parent, style='Surface.TFrame')
        self.app = app
        self.on_drag = on_drag
        self.items = []
        self.rows = []
        self.selected = None
        self.hover = None
        self.min_rows = rows
        self.box = app.card(self, 'Field.TFrame', padding=4)
        self.box.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(
            self.box,
            highlightthickness=0,
            borderwidth=0,
            height=app.px(self.ROW) * rows,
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
        scrolling.register(self.canvas, app.px(self.ROW))
        self.canvas.bind('<Up>', lambda e: self._key(-1))
        self.canvas.bind('<Down>', lambda e: self._key(1))

    # --- Listbox-like API -------------------------------------------------------------
    def size(self):
        return len(self.items)

    def insert(self, index, text):
        index = len(self.items) if index == 'end' else int(index)
        self.items.insert(index, text)
        self._rebuild()

    def delete(self, first, last=None):
        if first == 0 and last == 'end':
            self.items = []
        else:
            end = first if last is None else (len(self.items) - 1 if last == 'end' else last)
            del self.items[first : end + 1]
        if self.selected is not None and self.selected >= len(self.items):
            self.selected = None
        self._rebuild()

    def get(self, index):
        return self.items[index]

    def selection_set(self, index):
        self.selected = index if 0 <= index < len(self.items) else None
        self._paint()

    def selection_clear(self, first=0, last=None):
        self.selected = None
        self._paint()

    def curselection(self):
        return () if self.selected is None else (self.selected,)

    def nearest(self, y):
        """Row at ``y`` pixels from the top of the visible list."""
        if not self.items:
            return -1
        top = self.canvas.canvasy(0)
        index = int((top + y) // self.app.px(self.ROW))
        return max(0, min(len(self.items) - 1, index))

    def see(self, index):
        if not 0 <= index < len(self.items):
            return
        self.canvas.update_idletasks()
        row = self.app.px(self.ROW)
        total = max(row * len(self.items), 1)
        view_top = self.canvas.canvasy(0)
        view_height = self.canvas.winfo_height()
        top, bottom = index * row, (index + 1) * row
        if top < view_top:
            self.canvas.yview_moveto(top / total)
        elif bottom > view_top + view_height:
            self.canvas.yview_moveto(max(0, bottom - view_height) / total)

    # --- drawing ----------------------------------------------------------------------
    def _bar(self, first, last):
        # The bar always keeps its place: hiding it when the content just fits would change the width,
        # re-wrap the text and show it again, over and over.
        self.bar.set(first, last)

    def _rebuild(self):
        px, c = self.app.px, self.app.colors
        while len(self.rows) > len(self.items):
            self.rows.pop().destroy()
        while len(self.rows) < len(self.items):
            i = len(self.rows)
            row = tk.Frame(self.inner, height=px(self.ROW), bg=c['field'], cursor='hand2')
            row.pack_propagate(False)
            row.pack(fill='x')
            grip = tk.Label(row, text='⋮⋮', font=self.app.smallfont, width=2, anchor='center')
            grip.pack(side='left', padx=(px(6), px(4)))
            label = tk.Label(row, anchor='w', font=self.app.bodyfont, justify='left')
            label.pack(side='left', fill='x', expand=True, padx=(0, px(8)))
            for widget in (row, grip, label):
                widget.bind('<Button-1>', lambda e, n=i: self._click(n), add='+')
                widget.bind('<B1-Motion>', self._motion, add='+')
                widget.bind('<Enter>', lambda e, n=i: self._hover(n), add='+')
                widget.bind('<Leave>', lambda e: self._hover(None), add='+')
            row.grip, row.label = grip, label
            self.rows.append(row)
        self._fit()
        self._paint()

    def _fit(self, _event=None):
        """Long names end in "…" instead of being cut in the middle of a word."""
        room = self.canvas.winfo_width() - self.app.px(48)
        font = self.app.bodyfont
        for row, text in zip(self.rows, self.items, strict=True):
            shown = text
            if room > 40 and font.measure(text) > room:
                while shown and font.measure(shown + '…') > room:
                    shown = shown[:-1]
                shown = shown.rstrip() + '…'
            if row.label.cget('text') != shown:
                row.label.configure(text=shown)

    def _paint(self):
        c = self.app.colors
        for i, row in enumerate(self.rows):
            if i == self.selected:
                bg, fg = c['select'], c['ink']
            elif i == self.hover:
                bg, fg = c['hover'], c['ink']
            else:
                bg, fg = c['field'], c['ink']
            row.configure(bg=bg)
            row.label.configure(bg=bg, fg=fg)
            row.grip.configure(bg=bg, fg=c['muted'])

    def restyle(self):
        c = self.app.colors
        self.canvas.configure(bg=c['field'])
        self.inner.configure(bg=c['field'])
        self._paint()

    # --- events -----------------------------------------------------------------------
    def _click(self, index):
        self.canvas.focus_set()
        if index != self.selected:
            self.selection_set(index)
            self.event_generate('<<ListboxSelect>>')

    def _hover(self, index):
        if index != self.hover:
            self.hover = index
            self._paint()

    def _motion(self, event):
        if self.on_drag is None:
            return
        y = event.y_root - self.canvas.winfo_rooty()
        self.on_drag(self.nearest(y))

    def _key(self, step):
        if not self.items:
            return 'break'
        index = 0 if self.selected is None else max(0, min(len(self.items) - 1, self.selected + step))
        self._click(index)
        self.see(index)
        return 'break'
