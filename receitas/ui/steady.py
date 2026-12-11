"""Text that changes without pushing the rest of the window around.

A hint that appears under the pointer (or an example that changes as she types) used to grow and
shrink its label, so every button below it jumped up and down. ``SteadyText`` keeps a reserved
height: it starts with room for a few lines and only ever grows (a longer text gets its room once
and keeps it; ``room_for`` reserves the longest one from the start), so moving the pointer across the chips never moves anything else. Changes made in
quick succession are shown once, after a short pause, so a fast sweep of the pointer doesn't
repaint the window for every chip it crosses.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any

DELAY_MS = 40  # long enough to skip the chips the pointer only crosses, too short to notice


class SteadyText:
    """A label inside a frame of reserved height (it grows, never shrinks)."""

    def __init__(
        self,
        parent: Any,
        variable: tk.StringVar,
        style: str,
        frame_style: str,
        lines: int = 2,
        delay_ms: int = DELAY_MS,
        **label_options: Any,
    ) -> None:
        self.variable = variable
        self.delay_ms = delay_ms
        self._job: str | None = None
        self.frame = ttk.Frame(parent, style=frame_style)
        self.frame.pack_propagate(False)
        self.label = ttk.Label(self.frame, textvariable=variable, style=style, **label_options)
        self.label.pack(anchor='nw', fill='x')
        # Never placed: only measures how much room the longest text takes (see ``room_for``).
        self._probe = ttk.Label(self.frame, style=style, **label_options)
        self.reserved = self._line_height() * lines + 6  # the label's own padding included
        self.frame.configure(height=self.reserved)
        self.label.bind('<Configure>', lambda _event: self._grow(), add='+')
        variable.trace_add('write', lambda *_: self._grow())

    def _line_height(self) -> int:
        try:
            name = ttk.Style(self.label).lookup(str(self.label.cget('style')), 'font') or 'TkDefaultFont'
            return int(tkfont.nametofont(str(name)).metrics('linespace'))
        except (tk.TclError, ValueError):
            return 18

    def room_for(self, text: str) -> None:
        """Reserve exactly what ``text`` (the longest one it will show) takes at the current width."""
        try:
            self._probe.configure(text=text, wraplength=self.label.cget('wraplength'))
            needed = max(int(self._probe.winfo_reqheight()), int(self.label.winfo_reqheight()))
        except tk.TclError:
            return
        if needed != self.reserved:
            self.reserved = needed
            self.frame.configure(height=needed)

    def _grow(self) -> None:
        try:
            needed = int(self.label.winfo_reqheight())
        except tk.TclError:
            return
        if needed > self.reserved:
            self.reserved = needed
            self.frame.configure(height=needed)

    def show(self, text: str) -> None:
        """Show ``text`` after a short pause (a newer call replaces a pending one)."""
        if self._job is not None:
            try:
                self.frame.after_cancel(self._job)
            except tk.TclError:
                pass
        if self.delay_ms <= 0:
            self._set(text)
            return
        self._job = self.frame.after(self.delay_ms, lambda: self._set(text))

    def _set(self, text: str) -> None:
        self._job = None
        try:
            if self.frame.winfo_exists() and self.variable.get() != text:
                self.variable.set(text)
        except tk.TclError:
            pass

    def pack(self, **options: Any) -> None:
        """Place the reserved area (like ``Widget.pack``)."""
        self.frame.pack(**options)

    def grid(self, **options: Any) -> None:
        """Place the reserved area (like ``Widget.grid``)."""
        self.frame.grid(**options)


class _Width:
    """One ``on_width`` watcher: the width it last handled and the one waiting."""

    def __init__(self, widget: Any, callback: Any) -> None:
        self.widget, self.callback = widget, callback
        self.handled: int | None = None
        self.waiting: int | None = None
        self.job: str | None = None
        widget.bind('<Configure>', self._changed, add='+')

    def _changed(self, event: Any) -> None:
        if event.widget is not self.widget or event.width == self.handled:
            return
        self.waiting = event.width
        if self.handled is None:
            # Just appeared: wrapped right away, so it is never painted once at the wrong width.
            self.run()
            return
        if self.job is None:
            try:
                self.job = self.widget.after_idle(self.run)
                _WAITING.add(self)
            except tk.TclError:
                pass

    def run(self) -> None:
        """Handle the width that is waiting, if it really is a new one."""
        self.job = None
        _WAITING.discard(self)
        width, self.waiting = self.waiting, None
        if width is None or width == self.handled:
            return
        self.handled = width
        try:
            self.callback(width)
        except tk.TclError:
            pass  # the window closed meanwhile

    def now(self) -> None:
        """Handle it at once instead of at Tk's next idle moment."""
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
        self.run()


_WAITING: set[_Width] = set()


def waiting(window: Any) -> list[_Width]:
    """The re-wraps of this window (or of anything inside it) still waiting for an idle moment."""
    path = str(window)
    inside = path if path.endswith('.') else path + '.'
    return [w for w in _WAITING if str(w.widget) == path or str(w.widget).startswith(inside)]


def flush(window: Any) -> int:
    """Run them now (a window is about to be shown); returns how many there were."""
    jobs = waiting(window)
    for job in jobs:
        job.now()
    return len(jobs)


def on_width(widget: Any, callback: Any) -> None:
    """Call ``callback(width)`` when ``widget`` really changes width (not height), once per pass.

    Dragging a window edge sends dozens of size events a second, most of them for heights or
    for a width already handled. Re-wrapping every label on each of them made resizing slow and
    left half-drawn frames behind; here only a new width counts, and a burst of them is handled
    once, when Tk is about to draw.

    The callback must never change how wide ``widget`` itself ends up (text that asks for the width
    it was just wrapped to, inside a column sized by its content): the two would chase each other
    through a dozen layouts. Give such a column a fixed share instead (see ``steady.fixed_width``).
    """
    _Width(widget, callback)


def fixed_width(container: Any, width: int) -> None:
    """The container's width no longer depends on what is inside it (its content still fills it).

    Use it on a column that shares the window with others and holds text that wraps to its width.
    """
    container.configure(width=width)
    container.pack_propagate(False)
    container.grid_propagate(False)
