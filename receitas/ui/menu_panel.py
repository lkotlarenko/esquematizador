"""The app's own menu panel ("⋯ Mais opções", and the menus of Modelos de documento).

It replaces the long native menu (one narrow column of about thirty low-contrast lines) with a
panel of a few columns: a small heading per group, generous rows, the app's own colours (dark ink
on the card colour, a clear highlight under the pointer, a muted but readable colour when an action
isn't available right now), in light, dark, high-contrast and special-week colours alike. The arrow
keys move through it and Enter chooses, like in any menu.

It offers the small part of ``tk.Menu`` the window uses (``add_command``, ``add_separator``,
``entryconfigure``, ``entrycget``, ``invoke``, ``index``, ``configure``/``cget`` for colours), so the
rest of the app treats it like the menu it replaces.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

from receitas.ui import present
from receitas.ui.theme.palette import mix_colour

if TYPE_CHECKING:
    from receitas.ui.app import App


MIN_DISABLED_CONTRAST = 3.5  # an action that isn't available now: clearly fainter, still readable


def luminance(colour: str) -> float:
    """Relative luminance of ``#rrggbb`` (WCAG)."""
    h = colour.lstrip('#')
    channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two colours (1 to 21)."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable_disabled(disabled: str, ink: str, surface: str) -> str:
    """The theme's disabled colour, nudged toward the ink until it reads well on the panel."""
    colour, amount = disabled, 0.0
    while contrast(colour, surface) < MIN_DISABLED_CONTRAST and amount < 0.6:
        amount += 0.05
        colour = mix_colour(disabled, ink, amount)
    return colour


class _Entry:
    def __init__(self, label: str, command: Callable[[], object] | None, heading: bool = False) -> None:
        self.label = label
        self.command = command
        self.heading = heading
        self.state = 'normal'
        self.widget: tk.Label | None = None


class MenuPanel:
    """A popover panel with grouped actions (see the module docstring)."""

    def __init__(self, app: App, anchor: tk.Misc, align: str = 'right') -> None:
        self.app = app
        self.anchor = anchor
        self.align = align  # which edge of the button the panel lines up with
        self.owner = anchor.winfo_toplevel()  # the window it belongs to (a dialog's menu is the dialog's)
        self.entries: list[_Entry] = []
        self.columns: list[list[int]] = [[]]
        self.window: tk.Toplevel | None = None
        self.options: dict[str, str] = {}
        self.hover: int | None = None
        self.watching = False

    # --- building (the tk.Menu part the window uses) ------------------------------------------
    def add_heading(self, label: str) -> int:
        """A small title for the group that follows."""
        return self._add(_Entry(label, None, heading=True))

    def add_command(self, label: str = '', command: Callable[[], object] | None = None, **_: Any) -> int:
        """An action; returns its index (for ``entryconfigure`` and ``invoke``)."""
        return self._add(_Entry(label, command))

    def add_separator(self) -> None:
        """Start a new column."""
        if self.columns[-1]:
            self.columns.append([])

    def _add(self, entry: _Entry) -> int:
        self.entries.append(entry)
        index = len(self.entries) - 1
        self.columns[-1].append(index)
        return index

    def index(self, what: str | int) -> int:
        """``'end'`` is the last entry added."""
        return len(self.entries) - 1 if what == 'end' else int(what)

    def entryconfigure(self, index: int, state: str | None = None, **_: Any) -> None:
        """Enable or disable an action (``state='normal'`` / ``'disabled'``)."""
        if state is not None and self.entries[index].state != state:
            self.entries[index].state = state
            self._paint(index)

    def entrycget(self, index: int, option: str) -> str:
        """An action's ``state`` or ``label``."""
        if option == 'state':
            return self.entries[index].state
        if option == 'label':
            return self.entries[index].label
        raise tk.TclError(f'unknown option "{option}"')

    def invoke(self, index: int) -> None:
        """Run an action (as a click would), unless it is disabled."""
        entry = self.entries[index]
        if entry.heading or entry.state == 'disabled' or entry.command is None:
            return
        self.close()
        entry.command()

    def configure(self, **options: str) -> None:
        """Colours (``background``, ``foreground``…), kept for ``cget``; the panel follows the theme."""
        self.options.update({k: str(v) for k, v in options.items()})
        if self.window is not None:
            self.close()

    def cget(self, option: str) -> str:
        """A colour set with ``configure`` (the card colour by default)."""
        return self.options.get(option, self.colors().get('surface', ''))

    # --- colours -------------------------------------------------------------------------------
    def colors(self) -> dict[str, str]:
        """The panel's colours, from the current theme."""
        c = self.app.colors
        return {
            'surface': c['surface'],
            'ink': c['ink'],
            'heading': c['muted'],
            'hover': c['select'],
            'disabled': readable_disabled(c['disabled_ink'], c['ink'], c['surface']),
            'border': c['border'],
            'rule': c['pale'],
        }

    # --- showing --------------------------------------------------------------------------------
    def is_open(self) -> bool:
        """True while the panel is on screen."""
        return self.window is not None and bool(self.window.winfo_exists())

    def toggle(self) -> None:
        """The ⋯ button: open the panel, or close it when it is open."""
        if self.is_open():
            self.close()
        else:
            self.open()

    def open(self) -> None:
        """Show the panel under the ⋯ button, inside the screen."""
        self.close()
        app, px, c = self.app, self.app.px, self.colors()
        w = self.window = tk.Toplevel(self.owner)
        present.prepare(app, w)  # out of sight until it is in its place
        w.overrideredirect(True)
        w.configure(bg=c['border'])
        try:
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        body = tk.Frame(w, bg=c['surface'], padx=px(10), pady=px(10))
        body.pack(fill='both', expand=True, padx=1, pady=1)
        for col, indexes in enumerate(self.columns):
            column = tk.Frame(body, bg=c['surface'])
            column.grid(row=0, column=col, sticky='n', padx=(0 if col == 0 else px(6), 0))
            if col:
                tk.Frame(body, bg=c['rule'], width=1).grid(row=0, column=col, sticky='nsw')
            for i in indexes:
                self._build_row(column, i)
        w.bind('<Escape>', lambda e: self.close())
        w.bind('<FocusOut>', lambda e: self._maybe_close(), add='+')
        for key, across, down in (('Up', 0, -1), ('Down', 0, 1), ('Left', -1, 0), ('Right', 1, 0)):
            w.bind(f'<{key}>', partial(self._move, across, down))
        for key in ('Return', 'KP_Enter', 'space'):
            w.bind(f'<{key}>', self._choose)
        if not self.watching:
            # A click anywhere in its window closes the panel (bound once, for good).
            self.owner.bind('<Button-1>', self._click_outside, add='+')
            # Escape works even where the panel never gets the keyboard (macOS, some Linux desktops).
            self.owner.bind('<Escape>', self._escape, add='+')
            self.watching = True
        w.update_idletasks()
        x = self.anchor.winfo_rootx()
        if self.align == 'right':
            x += self.anchor.winfo_width() - w.winfo_reqwidth()
        y = self.anchor.winfo_rooty() + self.anchor.winfo_height() + px(4)
        x = max(0, min(x, w.winfo_screenwidth() - w.winfo_reqwidth() - 8))
        y = max(0, min(y, w.winfo_screenheight() - w.winfo_reqheight() - 48))
        w.geometry(f'+{x}+{y}')
        present.present(app, w)
        w.lift()
        w.focus_force()

    def _build_row(self, parent: tk.Frame, index: int) -> None:
        px, entry, c = self.app.px, self.entries[index], self.colors()
        if entry.heading:
            first = not parent.winfo_children()
            label = tk.Label(
                parent,
                text=entry.label.upper(),
                font=self.app.smallfont,
                bg=c['surface'],
                fg=c['heading'],
                anchor='w',
                padx=px(12),
                pady=px(2),
            )
            label.pack(fill='x', pady=(0 if first else px(10), px(2)))
        else:
            label = tk.Label(
                parent,
                text=entry.label,
                font=self.app.bodyfont,
                anchor='w',
                padx=px(12),
                pady=px(7),
                cursor='hand2',
            )
            label.pack(fill='x')
            label.bind('<Enter>', lambda e: self._hover(index))
            label.bind('<Leave>', lambda e: self._hover(None))
            label.bind('<ButtonRelease-1>', lambda e: self.invoke(index))
        entry.widget = label
        self._paint(index)

    def _choices(self, column: int) -> list[int]:
        """The actions of a column that can be chosen now."""
        return [
            i
            for i in self.columns[column]
            if not self.entries[i].heading and self.entries[i].state != 'disabled'
        ]

    def _move(self, across: int, down: int, _event: Any = None) -> str:
        """The arrow keys: the next action up or down (going around), or the same height in the next column."""
        columns = [c for c in range(len(self.columns)) if self._choices(c)]
        if not columns:
            return 'break'
        here = next((c for c in columns if self.hover in self._choices(c)), None)
        if here is None:
            self._hover(self._choices(columns[0])[0 if down >= 0 else -1])
            return 'break'
        choices = self._choices(here)
        if down:
            self._hover(choices[(choices.index(self.hover or 0) + down) % len(choices)])
            return 'break'
        target = self._choices(columns[(columns.index(here) + across) % len(columns)])
        widget = self.entries[self.hover or 0].widget
        if widget is not None:
            y = widget.winfo_rooty()

            def distance(i: int) -> int:
                other = self.entries[i].widget
                return abs(other.winfo_rooty() - y) if other is not None else 1 << 30

            self._hover(min(target, key=distance))
        return 'break'

    def _choose(self, _event: Any = None) -> str:
        if self.hover is not None:
            self.invoke(self.hover)
        return 'break'

    def _hover(self, index: int | None) -> None:
        previous, self.hover = self.hover, index
        for i in (previous, index):
            if i is not None:
                self._paint(i)

    def _paint(self, index: int) -> None:
        entry, c = self.entries[index], self.colors()
        widget = entry.widget
        if widget is None or entry.heading:
            return
        try:
            if not widget.winfo_exists():
                return
            if entry.state == 'disabled':
                widget.configure(bg=c['surface'], fg=c['disabled'], cursor='arrow')
            elif index == self.hover:
                widget.configure(bg=c['hover'], fg=c['ink'], cursor='hand2')
            else:
                widget.configure(bg=c['surface'], fg=c['ink'], cursor='hand2')
        except tk.TclError:
            pass

    def _click_outside(self, event: Any) -> None:
        if not self.is_open():
            return
        widget = event.widget
        if widget is self.anchor or str(widget).startswith(str(self.anchor)):
            return  # the ⋯ button itself toggles
        self.close()

    def _escape(self, _event: Any = None) -> None:
        if self.is_open():
            self.close()

    def _maybe_close(self) -> None:
        """Close when she goes to another program (clicks inside the window close it elsewhere).

        Some Linux desktops never give a borderless panel the keyboard focus at all, so only a
        focus that left the whole program counts here.
        """

        def later() -> None:
            if not self.is_open():
                return
            if self.owner.winfo_exists() and self.owner.focus_displayof() is None:
                self.close()

        self.app.root.after(120, later)

    def close(self) -> None:
        """Hide the panel."""
        if self.window is not None:
            try:
                self.window.destroy()
            except tk.TclError:
                pass
        self.window = None
        self.hover = None
        for entry in self.entries:
            entry.widget = None
