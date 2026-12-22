"""One mouse-wheel behaviour for the whole app.

The wheel scrolls whatever is under the pointer: a text box or list first (while it can still
move), then the page that holds it. It works for widgets created later too, since a single
application-wide binding finds the scrollable area at the moment of scrolling. Windows notches
(±120), macOS/touchpad small deltas and X11 buttons 4/5 are all understood.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Any, TypeVar

from receitas.ui.steady import on_width

if TYPE_CHECKING:
    from receitas.ui.app import App

_REGISTERED = '_wheel_scrolls'
_SELF_SCROLLING = (tk.Text, tk.Listbox, ttk.Treeview)
W = TypeVar('W', bound=tk.Misc)


def register(widget: W, step: int | None = None) -> W:
    """Mark a canvas (or anything with ``yview``) as a scrollable page."""
    setattr(widget, _REGISTERED, True)
    if step and isinstance(widget, tk.Canvas):
        widget.configure(yscrollincrement=step)
    return widget


# One notch of a mouse wheel moves three lines, as in Windows' own lists and documents (one line
# per notch made long lists crawl and repaint three times as often for the same distance).
LINES_PER_NOTCH = 3


def units(event: tk.Event) -> int:
    """Lines to scroll: negative = up."""
    num = getattr(event, 'num', 0)
    if num == 4:
        return -LINES_PER_NOTCH
    if num == 5:
        return LINES_PER_NOTCH
    delta = int(getattr(event, 'delta', 0) or 0)
    if not delta:
        return 0
    if abs(delta) >= 120:  # a mouse wheel: one notch = 120
        steps = abs(delta) // 120 * LINES_PER_NOTCH
    else:  # macOS and precise touchpads send many small values: follow them closely
        steps = max(1, min(abs(delta), 6) // 2 or 1)
    return -steps if delta > 0 else steps


def can_scroll(widget: Any, amount: int) -> bool:
    """True when ``widget`` (anything with ``yview``) still has room to move that way."""
    try:
        first, last = (float(x) for x in widget.yview())
    except (tk.TclError, ValueError, TypeError, AttributeError):
        return False
    return (amount < 0 and first > 0.0) or (amount > 0 and last < 1.0)


def target(widget: Any, amount: int) -> tuple[Any, bool]:
    """The widget that should move: ``(widget, handles_itself)`` or ``(None, False)``."""
    while widget is not None:
        if isinstance(widget, _SELF_SCROLLING) and can_scroll(widget, amount):
            return widget, True
        if getattr(widget, _REGISTERED, False) and can_scroll(widget, amount):
            return widget, False
        widget = getattr(widget, 'master', None)
    return None, False


def wheel(event: tk.Event) -> str | None:
    """Scroll the page (or text box) under the pointer; 'break' stops Tk from scrolling it twice."""
    amount = units(event)
    if not amount:
        return None
    # Tk 8.6 delivers wheel events to the widget under the pointer on Windows, macOS and Linux.
    under = event.widget if isinstance(event.widget, tk.Misc) else None
    if under is None:
        try:
            under = event.widget.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, AttributeError, KeyError):
            return None
    widget, handles_itself = target(under, amount)
    if widget is None or handles_itself:
        return None  # nothing to move here, or a text box / list scrolls itself
    # A quick spin sends many events before the window gets to paint: add them up and move once
    # when Tk is idle, so the list is repainted once instead of once per event.
    key = str(widget)
    pending = _PENDING.get(key)
    if pending is None:
        _PENDING[key] = [widget, amount]
        widget.after_idle(lambda: _flush(key))
    else:
        pending[1] += amount
    return 'break'


_PENDING: dict[str, list[Any]] = {}


def _flush(key: str) -> None:
    widget, amount = _PENDING.pop(key, (None, 0))
    try:
        if widget is not None and amount and widget.winfo_exists():
            widget.yview_scroll(amount, 'units')
    except tk.TclError:
        pass


def install(root: tk.Misc) -> None:
    """Once per app: route every wheel event through ``wheel``."""
    # The mark lives in the window's own Tcl interpreter, so it goes away with it.
    if root.tk.getboolean(root.tk.call('info', 'exists', 'esq_wheel_installed')):
        return
    root.tk.setvar('esq_wheel_installed', 1)
    for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        root.bind_all(sequence, wheel, add='+')


class ScrollFrame(ttk.Frame):
    """A vertically scrolling area. Put content in ``.inner``."""

    def __init__(
        self,
        parent: tk.Misc,
        app: App,
        inner_style: str = 'TFrame',
        padding: int | tuple[int, int, int, int] = 0,
        background: str | None = None,
    ) -> None:
        super().__init__(parent, style='Surface.TFrame' if inner_style == 'Surface.TFrame' else 'TFrame')
        self.app = app
        self.canvas = tk.Canvas(
            self,
            highlightthickness=0,
            borderwidth=0,
            bg=background or app.colors['surface' if inner_style == 'Surface.TFrame' else 'bg'],
        )
        self.bar = ttk.Scrollbar(
            self,
            orient='vertical',
            command=self.canvas.yview,
            style='Surface.Vertical.TScrollbar' if inner_style == 'Surface.TFrame' else 'Vertical.TScrollbar',
        )
        self.canvas.configure(yscrollcommand=self._bar)
        self.bar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inner = ttk.Frame(self.canvas, style=inner_style, padding=padding)
        self.item = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', self._content_changed, add='+')
        on_width(self.canvas, self._resized)  # a burst of size events: one re-layout, new widths only
        register(self.canvas, app.px(24))

    def _bar(self, first: float | str, last: float | str) -> None:
        # The bar always keeps its place: hiding it when the content just fits would change the width,
        # re-wrap the text and show it again, over and over.
        self.bar.set(first, last)

    def _content_changed(self, _event: tk.Event | None = None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def _resized(self, width: int) -> None:
        self.canvas.itemconfigure(self.item, width=width)

    def see(self, widget: tk.Misc) -> None:
        """Scroll so ``widget`` (inside ``.inner``) is visible."""
        self.canvas.update_idletasks()
        total = max(1, self.inner.winfo_height())
        top = widget.winfo_rooty() - self.inner.winfo_rooty()
        bottom = top + widget.winfo_height()
        view_top = self.canvas.canvasy(0)
        view_bottom = view_top + self.canvas.winfo_height()
        if top < view_top:
            self.canvas.yview_moveto(top / total)
        elif bottom > view_bottom:
            self.canvas.yview_moveto(max(0, bottom - self.canvas.winfo_height()) / total)
            # The page moves in whole steps, which may stop just short of the widget's last pixels.
            if self.canvas.canvasy(0) + self.canvas.winfo_height() < bottom:
                self.canvas.yview_scroll(1, 'units')

    def restyle(self) -> None:
        """Take the background of the current theme."""
        style = self.inner.cget('style')
        self.canvas.configure(bg=self.app.colors['surface' if style == 'Surface.TFrame' else 'bg'])
