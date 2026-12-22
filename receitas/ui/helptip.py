"""A small "?" beside a feature that isn't obvious: one click opens a short tip card right there.

The card says in two or three sentences what the feature is for and, when there is more to read,
offers "Ver no Como usar" (opening that topic). It is built out of sight and placed before it is
shown, so nothing ever flashes in a corner of the screen (Windows draws a new window at (0, 0)
for a moment otherwise). Escape, a click elsewhere or a second click on "?" closes it.
"""

from __future__ import annotations

import time
import tkinter as tk
import weakref
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from receitas.ui import present

if TYPE_CHECKING:
    from receitas.ui.app import App

# A click on "?" right after the card closed because the pointer left it is the same click: the
# card stays closed instead of opening again.
REOPEN_GUARD_S = 0.25


class HelpTip:
    """The "?" button and its tip card. ``on_card`` is True when it sits on a card (surface)."""

    def __init__(
        self,
        app: App,
        parent: tk.Misc,
        text: str,
        title: str = '',
        topic: int | None = None,
        on_card: bool = False,
    ) -> None:
        self.app, self.text, self.title, self.topic = app, text, title, topic
        self.card: tk.Toplevel | None = None
        self.closed_at = 0.0
        size = app.px(16)
        self.button = ttk.Button(
            parent,
            image=app.icon('help', size, app.colors['muted']),
            style='CardTip.TButton' if on_card else 'Tip.TButton',
            command=self.toggle,
            takefocus=True,
            cursor='hand2',
        )
        self.button.bind('<Destroy>', lambda e: self.close() if e.widget is self.button else None, add='+')
        tips = getattr(app, 'help_tips', None)
        if tips is None:
            tips = app.help_tips = weakref.WeakSet()
        tips.add(self)  # recoloured with the theme (``recolor_tips``)

    def recolor(self) -> None:
        """The "?" in the new theme's colours."""
        if self.button.winfo_exists():
            self.button.configure(image=self.app.icon('help', self.app.px(16), self.app.colors['muted']))

    def pack(self, **options: Any) -> HelpTip:
        """Pack the "?" button (returns itself, to keep a reference in one line)."""
        self.button.pack(**options)
        return self

    def grid(self, **options: Any) -> HelpTip:
        """Grid the "?" button."""
        self.button.grid(**options)
        return self

    def is_open(self) -> bool:
        """True while the tip card is on screen."""
        return self.card is not None and bool(self.card.winfo_exists())

    def toggle(self) -> None:
        """Open the tip, or close it when it is open."""
        if self.is_open():
            self.close()
        elif time.monotonic() - self.closed_at > REOPEN_GUARD_S:
            self.open()

    def open(self) -> None:
        """Build the card out of sight, put it beside the "?" (inside the screen), then show it."""
        if not self.button.winfo_viewable():
            return  # only beside a "?" she can see (never in a corner of the screen)
        app, px, c = self.app, self.app.px, self.app.colors
        w = self.card = tk.Toplevel(self.button)
        present.prepare(app, w)  # out of sight until it is in its place
        w.overrideredirect(True)
        w.configure(bg=c['border'])
        try:
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        body = tk.Frame(w, bg=c['surface'], padx=px(14), pady=px(12))
        body.pack(fill='both', expand=True, padx=1, pady=1)
        wrap = px(320)
        if self.title:
            tk.Label(
                body, text=self.title, font=app.smallboldfont, bg=c['surface'], fg=c['ink'], anchor='w'
            ).pack(fill='x')
        tk.Label(
            body,
            text=self.text,
            font=app.bodyfont,
            bg=c['surface'],
            fg=c['ink'],
            justify='left',
            anchor='w',
            wraplength=wrap,
        ).pack(fill='x', pady=(px(4) if self.title else 0, 0))
        if self.topic is not None:
            more = tk.Label(
                body,
                text='Ver no Como usar',
                image=app.icon('chevron_right', 16, c['accent']),
                compound='right',
                padx=0,
                font=app.smallboldfont,
                bg=c['surface'],
                fg=c['accent'],
                cursor='hand2',
                anchor='w',
            )
            more.pack(fill='x', pady=(px(8), 0))
            more.bind('<ButtonRelease-1>', lambda e: self.more())
        w.bind('<Escape>', lambda e: self.close())
        w.bind('<FocusOut>', lambda e: w.after(80, self._focus_left), add='+')
        w.update_idletasks()
        x = self.button.winfo_rootx()
        y = self.button.winfo_rooty() + self.button.winfo_height() + px(4)
        if x + w.winfo_reqwidth() > w.winfo_screenwidth() - 8:
            x = self.button.winfo_rootx() + self.button.winfo_width() - w.winfo_reqwidth()
        if y + w.winfo_reqheight() > w.winfo_screenheight() - 48:
            y = self.button.winfo_rooty() - w.winfo_reqheight() - px(4)  # above, near the bottom edge
        x = max(0, min(x, w.winfo_screenwidth() - w.winfo_reqwidth() - 8))
        y = max(0, y)
        w.geometry(f'+{x}+{y}')
        present.present(app, w)
        w.lift()
        w.focus_force()

    def _focus_left(self) -> None:
        """The keyboard went elsewhere (a click outside): close, unless the focus is still inside."""
        if not self.is_open() or self.card is None:
            return
        try:
            inside = str(self.card.focus_get() or '').startswith(str(self.card))
        except (KeyError, tk.TclError):
            inside = False
        if not inside:
            self.close()

    def more(self) -> None:
        """Ver no Como usar: that topic, in the guide."""
        self.close()
        if self.topic is not None:
            self.app.help(self.topic)

    def close(self) -> None:
        """Close the card (if it is open)."""
        if self.card is not None:
            try:
                if self.card.winfo_exists():
                    self.card.destroy()
            except tk.TclError:
                pass
            self.card = None
            self.closed_at = time.monotonic()


def recolor_tips(app: App) -> None:
    """Every "?" still on screen, in the new theme's colours (called when the theme changes)."""
    for tip in list(getattr(app, 'help_tips', ())):
        tip.close()
        tip.recolor()
