"""Small building blocks used by every window: the app icon, scaled sizes, cached icons, cards and
text boxes, and the Ctrl+ / Ctrl− text size."""

import base64
import pkgutil
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import ImageTk

from receitas.ui import assets

# One spacing scale for the whole app, in pixels at 100 % (``space()`` scales them for the screen).
SPACE = {'xs': 4, 'sm': 8, 'md': 12, 'lg': 16, 'xl': 24, 'xxl': 32}


class WidgetsMixin:
    """Small building blocks: icon, scaled sizes, spacing, cards, text boxes, text size."""

    def install_icon(self):
        # Read through the package, so it works from the source files and from the installed app.
        try:
            data = pkgutil.get_data('receitas', 'icon.png')
            if data:
                self.app_icon = tk.PhotoImage(data=base64.b64encode(data).decode('ascii'))
                self.root.iconphoto(True, self.app_icon)
                if sys.platform == 'win32':
                    # The .ico sits in the receitas package folder (receitas/ui/theme/ → receitas/).
                    ico = Path(__file__).resolve().parents[2] / 'Receitas.ico'
                    if ico.is_file():
                        self.root.iconbitmap(default=str(ico))
                self.header_icon = self.app_icon.subsample(6, 6)
        except (OSError, tk.TclError):
            pass

    # --- drawing helpers -------------------------------------------------
    def px(self, value):
        """Scale a size for high-resolution screens."""
        return max(1, round(value * getattr(self, 'ui_scale', 1.0)))

    def space(self, size):
        """A step of the spacing scale (``'xs'`` 4 … ``'xxl'`` 32), scaled for the screen."""
        return self.px(SPACE[size])

    def icon(self, name, size=18, color=None, key=None):
        """A cached PhotoImage icon in the current theme colours."""
        color = color or self.colors['ink']
        size = self.px(size)
        cache_key = (name, size, color)
        if cache_key not in self._icon_cache:
            self._icon_cache[cache_key] = ImageTk.PhotoImage(assets.icon(name, size, color), master=self.root)
        return self._icon_cache[cache_key]

    # Inner padding of every rounded container, all on the spacing scale (``SPACE``).
    CARD_PADDING = {
        'Card.TFrame': SPACE['lg'],
        'CardSelected.TFrame': SPACE['lg'],
        'CardHover.TFrame': SPACE['lg'],
        'Hero.TFrame': SPACE['xl'],
        'Field.TFrame': SPACE['sm'],
        'FieldFocus.TFrame': SPACE['sm'],
        'ReadonlyField.TFrame': SPACE['sm'],
        'Inset.TFrame': SPACE['md'],
        'Toast.TFrame': (SPACE['lg'], SPACE['md']),
        'Look.TFrame': (SPACE['lg'], SPACE['sm']),
        'Ready.TFrame': (SPACE['lg'], SPACE['sm']),
        'Attention.TFrame': (SPACE['lg'], SPACE['sm']),
        'Queued.TFrame': (SPACE['lg'], SPACE['sm']),
    }

    def card(self, parent, style='Card.TFrame', padding=None):
        """A rounded container; ttk frames take padding per widget, so it is set here."""
        pad = self.CARD_PADDING.get(style, 12) if padding is None else padding
        pad = tuple(self.px(p) for p in pad) if isinstance(pad, tuple) else self.px(pad)
        return ttk.Frame(parent, style=style, padding=pad)

    def apply_text_style(self, t):
        c = self.colors
        readonly = getattr(t, 'readonly', False)
        t.configure(
            font=self.bodyfont,
            bg=c['field'] if not readonly else c['surface_alt'],
            fg=c['ink'],
            insertbackground=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            highlightthickness=0,
            borderwidth=0,
            relief='flat',
        )
        if getattr(t, 'container', None) is not None and not readonly:
            t.container.configure(style='Field.TFrame')
        if readonly and getattr(t, 'container', None) is not None:
            t.container.configure(style='ReadonlyField.TFrame')
        t.tag_configure('evidence', background=c['highlight'], foreground=c['ink'])
        t.tag_configure('placeholder', foreground=c['muted'])

    def polish_text(self, t):
        self.text_widgets.append(t)
        self.apply_text_style(t)
        t.bind(
            '<Destroy>',
            lambda e: self.text_widgets.remove(t) if e.widget is t and t in self.text_widgets else None,
            add='+',
        )
        return t

    def textbox(self, parent, height=4, readonly=False, scroll=True):
        """A multi-line text area inside a rounded field (focus shows an accent border)."""
        container = self.card(parent, 'Field.TFrame')
        t = tk.Text(
            container, wrap='word', height=height, width=1, padx=self.px(6), pady=self.px(4), undo=True
        )
        t.container = container
        t.readonly = readonly
        if scroll:
            sb = ttk.Scrollbar(container, command=t.yview, style='Field.Vertical.TScrollbar')
            sb.pack(side='right', fill='y')
            t.configure(yscrollcommand=sb.set)
        t.pack(side='left', fill='both', expand=True)
        container.pack(fill='both', expand=True)
        if not readonly:
            t.bind('<FocusIn>', lambda e: container.configure(style='FieldFocus.TFrame'), add='+')
            t.bind('<FocusOut>', lambda e: container.configure(style='Field.TFrame'), add='+')
        return self.polish_text(t)

    TEXT_SIZES = (11, 12, 14, 16, 18)

    def change_text_size(self, step):
        """Ctrl+ and Ctrl− : bigger or smaller letters right away (saved like in Configurações)."""
        sizes = self.TEXT_SIZES
        current = self.settings.get('font_size', 12)
        index = min(range(len(sizes)), key=lambda i: abs(sizes[i] - current))
        new = sizes[max(0, min(len(sizes) - 1, index + step))]
        if new == current:
            return
        self.settings['font_size'] = new
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError:
            pass  # still applied for now; Configurações will try to save again
        self.style()
        self.adjust_access_size()
        labels = {11: 'pequenas', 12: 'normais', 14: 'grandes', 16: 'muito grandes', 18: 'enormes'}
        self.toast(f'Letras {labels[new]}', 'info')

    def adjust_access_size(self):
        size = self.settings.get('font_size', 12)
        if size >= 15:
            width = min(self.root.winfo_screenwidth() - 50, max(self.root.winfo_width(), 1180))
            height = min(self.root.winfo_screenheight() - 70, max(self.root.winfo_height(), 780))
            self.root.geometry(f'{width}x{height}')
