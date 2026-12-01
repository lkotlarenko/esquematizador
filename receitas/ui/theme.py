"""Calm, rounded look for every screen: palette, fonts, ttk styles and drawn shapes.

The theme follows the computer's light/dark mode by default ("Automático").
Rounded cards, buttons, fields, badges and switches are Pillow-drawn images used
as 9-slice ttk elements, so the classic Tk widgets keep working underneath.
"""

import base64
import pkgutil
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

from PIL import ImageTk

from receitas.domain import seasons
from receitas.ui import assets
from receitas.ui.system_theme import resolve_dark

# Light palette defaults, also used before the first style() call.
BG = '#faf6f3'
INK = '#392b38'
MUTED = '#6c5a67'
ACCENT = '#9b4770'
PALE = '#f2e4eb'

# Preferred interface fonts per platform; the first installed one wins.
FONT_CANDIDATES = {
    'win32': ('Segoe UI', 'Tahoma', 'Arial'),
    'darwin': ('SF Pro Text', 'Helvetica Neue', 'Helvetica', 'Arial'),
    'linux': ('Inter', 'Cantarell', 'Noto Sans', 'Ubuntu', 'DejaVu Sans', 'Liberation Sans'),
}


def pick_font_family(root, platform=None):
    """Return a font family that exists on this computer (never a missing Windows-only font)."""
    platform = platform or sys.platform
    key = 'win32' if platform.startswith('win') else 'darwin' if platform == 'darwin' else 'linux'
    try:
        installed = {f.lower(): f for f in tkfont.families(root)}
    except tk.TclError:
        installed = {}
    for name in FONT_CANDIDATES[key]:
        if name.lower() in installed:
            return installed[name.lower()]
    return tkfont.nametofont('TkDefaultFont', root=root).actual('family')


def palette_for(dark, contrast=False):
    """All colours used by the interface, as one dictionary."""
    if dark:
        c = dict(
            bg='#1f1a22',
            surface='#2a232d',
            surface_alt='#332a36',
            ink='#f7ecf3',
            muted='#cdb9c7',
            accent='#f2a7cf',
            chart_a='#c9739f',  # chart colours: checked for colour-blind separation
            chart_b='#b5852a',
            accent_ink='#2a1622',
            accent_hover='#f7bddb',
            accent_pressed='#e48fbd',
            pale='#3b2f3e',
            hover='#41344a',
            pressed='#4b3c52',
            border='#4a3d4c',
            field='#251f28',
            disabled_bg='#2e2831',
            disabled_ink='#857684',
            select='#5a4258',
            highlight='#2f4a3a',
            ready_bg='#20392f',
            ready_ink='#9fe0bd',
            look_bg='#47361f',
            look_ink='#ffd59a',
            attention_bg='#4c2433',
            attention_ink='#ffb3c4',
            queued_bg='#353038',
            queued_ink='#d7c9d3',
            toast_bg='#f7ecf3',
            toast_ink='#2a1f2b',
            toast_action='#8a3d63',
            switch_off='#5b4d5e',
        )
        if contrast:
            c.update(bg='#120e14', surface='#1d171f', ink='#ffffff', muted='#eadbe5', border='#a5859b')
    else:
        c = dict(
            bg=BG,
            surface='#ffffff',
            surface_alt='#f6eef2',
            ink=INK,
            muted=MUTED,
            accent=ACCENT,
            chart_a=ACCENT,
            chart_b='#b07a12',
            accent_ink='#ffffff',
            accent_hover='#8a3d63',
            accent_pressed='#783455',
            pale=PALE,
            hover='#ead3df',
            pressed='#dfbccd',
            border='#e6d9e0',
            field='#ffffff',
            disabled_bg='#efe9ec',
            disabled_ink='#a3949e',
            select='#f0d9e5',
            highlight='#e3f1d8',
            ready_bg='#e3f3e8',
            ready_ink='#1e6b43',
            look_bg='#fff1d9',
            look_ink='#8a5200',
            attention_bg='#fde3e8',
            attention_ink='#a1243f',
            queued_bg='#f1ecef',
            queued_ink='#6c5a67',
            toast_bg='#2f2530',
            toast_ink='#fbf3f8',
            toast_action='#f7bddb',
            switch_off='#d6cad1',
        )
        if contrast:
            c.update(bg='#ffffff', ink='#140d15', muted='#3d2f39', accent='#74204c', border='#8f6f84')
    return c


# Seasonal accents (readability checked: ≥ 5:1 for text, light and dark). Status colours never change.
SEASON_PALETTES = {
    'natal': (
        dict(
            accent='#b3263a',
            accent_hover='#9a1f31',
            accent_pressed='#851a2a',
            pale='#f9e3e6',
            hover='#f3d0d5',
            pressed='#eab9c0',
            select='#f6dadf',
            chart_a='#b3263a',
            toast_action='#ffb3be',
            effect='#2e7d4f',
            effect_alt='#c9d8e8',
        ),
        dict(
            accent='#ff8f9e',
            accent_ink='#2a1216',
            accent_hover='#ffa9b4',
            accent_pressed='#f27a8b',
            pale='#3d2a2e',
            hover='#47303a',
            pressed='#52363f',
            select='#5c3b42',
            chart_a='#e0707f',
            toast_action='#a3243a',
            effect='#7fd3a0',
            effect_alt='#f4f1f6',
        ),
    ),
    'ano_novo': (
        dict(
            accent='#8a6400',
            accent_hover='#745400',
            accent_pressed='#614600',
            pale='#f6edd6',
            hover='#efe0bb',
            pressed='#e6d19e',
            select='#f3e6c4',
            chart_a='#8a6400',
            toast_action='#f2cf73',
            effect='#c9a227',
            effect_alt='#b3263a',
        ),
        dict(
            accent='#f2c45a',
            accent_ink='#2a2008',
            accent_hover='#f7d47f',
            accent_pressed='#e3b13f',
            pale='#3a3324',
            hover='#453c2a',
            pressed='#504530',
            select='#5a4d33',
            chart_a='#d9a93c',
            toast_action='#8a6400',
            effect='#f2c45a',
            effect_alt='#f7a6c7',
        ),
    ),
    'pascoa': (
        dict(
            accent='#6f45a8',
            accent_hover='#5e3a91',
            accent_pressed='#4f317a',
            pale='#ece4f6',
            hover='#ded0f0',
            pressed='#cfbbe8',
            select='#e6dbf4',
            chart_a='#6f45a8',
            toast_action='#d4bfff',
            effect='#b9a0e6',
            effect_alt='#f2c45a',
        ),
        dict(
            accent='#c9aaff',
            accent_ink='#1e1430',
            accent_hover='#d8c0ff',
            accent_pressed='#b793f5',
            pale='#322b40',
            hover='#3b324c',
            pressed='#453a58',
            select='#4c4063',
            chart_a='#a98ae0',
            toast_action='#6f45a8',
            effect='#c9aaff',
            effect_alt='#f2d27a',
        ),
    ),
    'maes': (
        dict(
            accent='#b8366a',
            accent_hover='#9f2d5b',
            accent_pressed='#87264d',
            pale='#fbe3ec',
            hover='#f5cfdd',
            pressed='#edb8cc',
            select='#f8d9e5',
            chart_a='#b8366a',
            toast_action='#ffb3cf',
            effect='#e57fa6',
            effect_alt='#c9a2e8',
        ),
        dict(
            accent='#ff9cc2',
            accent_ink='#2b1420',
            accent_hover='#ffb6d2',
            accent_pressed='#f285b0',
            pale='#3f2a35',
            hover='#4a313e',
            pressed='#553847',
            select='#5e3d4f',
            chart_a='#e07fa6',
            toast_action='#b8366a',
            effect='#ff9cc2',
            effect_alt='#d9b8ff',
        ),
    ),
    'junina': (
        dict(
            accent='#a94a12',
            accent_hover='#913f0e',
            accent_pressed='#7a350c',
            pale='#fbe7d9',
            hover='#f5d4bd',
            pressed='#edc0a0',
            select='#f8decb',
            chart_a='#a94a12',
            toast_action='#ffb98a',
            effect='#e8a33d',
            effect_alt='#2e7dbf',
        ),
        dict(
            accent='#ffab73',
            accent_ink='#2b170a',
            accent_hover='#ffc095',
            accent_pressed='#f2955a',
            pale='#3e2e24',
            hover='#49362a',
            pressed='#543d30',
            select='#5d4435',
            chart_a='#e08a52',
            toast_action='#a94a12',
            effect='#ffcf6b',
            effect_alt='#7fb8e8',
        ),
    ),
}


def seasonal_palette(colors, season, dark):
    """The palette with the season's accents (None or unknown season: unchanged)."""
    if season not in SEASON_PALETTES:
        return colors
    return dict(colors, **SEASON_PALETTES[season][1 if dark else 0])


BADGE_ICONS = {'ready': 'check', 'look': 'eye', 'attention': 'alert', 'queued': 'clock', 'working': 'spinner'}


# Keyboard shortcuts: Ctrl everywhere, and also ⌘ (Command) on a Mac, where people expect it.
SHORTCUT_MODIFIERS = ('Control', 'Command') if sys.platform == 'darwin' else ('Control',)


def bind_shortcut(widget, key, handler, add=None):
    """Bind Ctrl+key (and ⌘+key on macOS). ``key`` is a Tk key name such as 'f' or 'plus'."""
    for modifier in SHORTCUT_MODIFIERS:
        widget.bind(f'<{modifier}-{key}>', handler, add=add)


def safe_grab(window, tries=20):
    """Make a window modal once it is on screen (a grab before that fails with "not viewable")."""
    try:
        if window.winfo_exists():
            window.grab_set()
    except tk.TclError:
        if tries and window.winfo_exists():
            window.after(50, lambda: safe_grab(window, tries - 1))


class ThemeMixin:
    def install_icon(self):
        # The image is embedded inside the zipapp, independent of the working directory.
        try:
            data = pkgutil.get_data('receitas', 'icon.png')
            if data:
                self.app_icon = tk.PhotoImage(data=base64.b64encode(data).decode('ascii'))
                self.root.iconphoto(True, self.app_icon)
                if sys.platform == 'win32':
                    # A real file only in the installed app (not inside the old .pyz archive).
                    ico = Path(__file__).resolve().parent.parent / 'Receitas.ico'
                    if ico.is_file():
                        self.root.iconbitmap(default=str(ico))
                self.header_icon = self.app_icon.subsample(6, 6)
        except (OSError, tk.TclError):
            pass

    # --- drawing helpers -------------------------------------------------
    def px(self, value):
        """Scale a size for high-resolution screens."""
        return max(1, round(value * getattr(self, 'ui_scale', 1.0)))

    def icon(self, name, size=18, color=None, key=None):
        """A cached PhotoImage icon in the current theme colours."""
        color = color or self.colors['ink']
        size = self.px(size)
        cache_key = (name, size, color)
        if cache_key not in self._icon_cache:
            self._icon_cache[cache_key] = ImageTk.PhotoImage(assets.icon(name, size, color), master=self.root)
        return self._icon_cache[cache_key]

    def _image(self, pil):
        photo = ImageTk.PhotoImage(pil, master=self.root)
        self._theme_images.append(photo)
        return photo

    def _box(self, fill, parent, radius, outline=None, width=1, middle=48):
        """A 9-slice rounded box image, with the parent colour baked into the corners.

        ttk *tiles* the middle of the image to fill the widget. A roomy middle keeps that
        to a few dozen copies per redraw (a 2 px middle made Windows redraws very slow).
        """
        r = self.px(radius)
        size = 2 * r + 4 + middle
        img = assets.rounded(size, size, 0, parent)
        img.alpha_composite(assets.rounded(size, size, r, fill, outline, width))
        return self._image(img), r + 2

    def _element(self, name, states, radius, parent, sticky='nsew', kind=None, middle=48):
        """Create a uniquely named image element; ``states`` maps ttk state specs to (fill, outline)."""
        # ttk finds some parts by the last name segment (a progress bar's fill must end in 'pbar').
        element = f'{name}.e{self._theme_generation}' + (f'.{kind}' if kind else '')
        images = {}
        for spec, (fill, outline) in states.items():
            images[spec], border = self._box(fill, parent, radius, outline, middle=middle)
        default = images.pop('')
        state_args = [(spec, img) for spec, img in images.items()]
        # The slice border must not also become inner padding: styles set their own padding.
        self.ttk_style.element_create(
            element,
            'image',
            default,
            *state_args,
            border=border,
            padding=0,
            sticky=sticky,
            # Minimum size = the corners only; otherwise the image size would inflate every widget.
            width=2 * border,
            height=2 * border,
        )
        return element

    def _button_style(
        self, style, parent, fill, ink, hover, pressed, radius=12, padding=(16, 9), outline=None
    ):
        c = self.colors
        element = self._element(
            style,
            {
                '': (fill, outline),
                'disabled': (c['disabled_bg'] if fill != parent else parent, None),
                'pressed': (pressed, outline),
                'active': (hover, outline),
                'focus': (fill, c['accent']),
            },
            radius,
            parent,
        )
        st = self.ttk_style
        st.layout(
            style,
            [
                (
                    element,
                    {
                        'sticky': 'nsew',
                        'children': [
                            (
                                'Button.padding',
                                {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]},
                            )
                        ],
                    },
                )
            ],
        )
        st.configure(
            style, padding=(self.px(padding[0]), self.px(padding[1])), foreground=ink, anchor='center'
        )
        st.map(style, foreground=[('disabled', c['disabled_ink'])])

    def _frame_style(self, style, fill, parent, radius, outline=None, padding=16):
        element = self._element(style, {'': (fill, outline)}, radius, parent)
        self.ttk_style.layout(style, [(element, {'sticky': 'nsew'})])
        self.ttk_style.configure(style, padding=self.px(padding), background=fill)

    def _label_box_style(self, style, fill, parent, ink, radius, padding=(10, 4), font=None):
        element = self._element(style, {'': (fill, None)}, radius, parent)
        self.ttk_style.layout(
            style,
            [
                (
                    element,
                    {
                        'sticky': 'nsew',
                        'children': [
                            (
                                'Label.padding',
                                {'sticky': 'nsew', 'children': [('Label.label', {'sticky': 'nsew'})]},
                            )
                        ],
                    },
                )
            ],
        )
        self.ttk_style.configure(
            style,
            padding=(self.px(padding[0]), self.px(padding[1])),
            foreground=ink,
            background=fill,
            font=font or self.smallboldfont,
        )

    def _entry_style(self, style, parent):
        c = self.colors
        element = self._element(
            style,
            {
                '': (c['field'], c['border']),
                'focus': (c['field'], c['accent']),
                'disabled': (c['disabled_bg'], c['border']),
            },
            10,
            parent,
        )
        self.ttk_style.layout(
            style,
            [
                (
                    element,
                    {
                        'sticky': 'nsew',
                        'children': [
                            (
                                'Entry.padding',
                                {'sticky': 'nsew', 'children': [('Entry.textarea', {'sticky': 'nsew'})]},
                            )
                        ],
                    },
                )
            ],
        )
        self.ttk_style.configure(
            style,
            padding=(self.px(12), self.px(8)),
            foreground=c['ink'],
            fieldbackground=c['field'],
            insertcolor=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
        )

    def _switch_style(self, style, parent):
        c = self.colors
        w, h = self.px(42), self.px(24)

        def img(on, active=False):
            base = assets.rounded(w, h, 0, parent)
            track = c['accent_hover'] if (on and active) else c['accent'] if on else c['switch_off']
            base.alpha_composite(assets.switch(w, h, on, track, track, '#ffffff'))
            return self._image(base)

        element = f'{style}.ind{self._theme_generation}'
        self.ttk_style.element_create(
            element,
            'image',
            img(False),
            ('selected', 'active', img(True, True)),
            ('selected', img(True)),
            ('active', img(False, True)),
            sticky='w',
        )
        self.ttk_style.layout(
            style,
            [
                (
                    'Checkbutton.padding',
                    {
                        'sticky': 'nsew',
                        'children': [
                            (element, {'side': 'left', 'sticky': ''}),
                            ('Checkbutton.label', {'side': 'left', 'sticky': 'w'}),
                        ],
                    },
                )
            ],
        )
        self.ttk_style.configure(
            style, background=parent, foreground=c['ink'], padding=(0, self.px(5)), font=self.bodyfont
        )
        self.ttk_style.map(
            style, background=[('active', parent)], foreground=[('disabled', c['disabled_ink'])]
        )

    def _choice_style(self, style, parent, radio=False):
        """Rounded check boxes and round option buttons (Pillow-drawn once per theme and size)."""
        c = self.colors
        size = self.px(18)

        gap = self.px(8)  # room between the box and its text, part of the picture itself

        def img(on, hover=False, disabled=False):
            base = assets.rounded(size + gap, size, 0, parent)
            fill = c['disabled_bg'] if disabled else c['field']
            accent = c['disabled_ink'] if disabled else c['accent']
            mark = (
                assets.radio(size, on, fill, c['border'], accent, hover)
                if radio
                else (assets.checkbox(size, on, fill, c['border'], accent, c['accent_ink'], hover))
            )
            base.alpha_composite(mark, (0, 0))
            return self._image(base)

        element = f'{style}.ind{self._theme_generation}'
        self.ttk_style.element_create(
            element,
            'image',
            img(False),
            ('disabled', 'selected', img(True, disabled=True)),
            ('disabled', img(False, disabled=True)),
            ('selected', 'active', img(True, True)),
            ('selected', img(True)),
            ('active', img(False, True)),
            sticky='w',
        )
        part = 'Radiobutton' if radio else 'Checkbutton'
        self.ttk_style.layout(
            style,
            [
                (
                    f'{part}.padding',
                    {
                        'sticky': 'nsew',
                        'children': [
                            (element, {'side': 'left', 'sticky': ''}),
                            (
                                f'{part}.focus',
                                {
                                    'side': 'left',
                                    'sticky': 'w',
                                    'children': [(f'{part}.label', {'sticky': 'nswe'})],
                                },
                            ),
                        ],
                    },
                )
            ],
        )
        self.ttk_style.configure(
            style,
            background=parent,
            foreground=c['ink'],
            padding=(0, self.px(4)),
            font=self.bodyfont,
            focuscolor=parent,
        )
        self.ttk_style.map(
            style, background=[('active', parent)], foreground=[('disabled', c['disabled_ink'])]
        )

    def _combobox_style(self, style, parent):
        """A rounded selector with a soft chevron (no square arrow box)."""
        c = self.colors
        field = self._element(
            style + '.Field',
            {
                '': (c['field'], c['border']),
                'focus': (c['field'], c['accent']),
                'active': (c['field'], c['accent']),
                'disabled': (c['disabled_bg'], c['border']),
            },
            10,
            parent,
        )
        size = self.px(18)
        arrow = f'{style}.e{self._theme_generation}.downarrow'
        self.ttk_style.element_create(
            arrow,
            'image',
            self.icon('chevron_down', 18, c['accent']),
            ('disabled', self.icon('chevron_down', 18, c['disabled_ink'])),
            sticky='',
            padding=(0, 0, self.px(10), 0),
            width=size + self.px(10),
        )
        self.ttk_style.layout(
            style,
            [
                (
                    field,
                    {
                        'sticky': 'nswe',
                        'children': [
                            (arrow, {'side': 'right', 'sticky': 'ns'}),
                            (
                                'Combobox.padding',
                                {
                                    'expand': '1',
                                    'sticky': 'nswe',
                                    'children': [('Combobox.textarea', {'sticky': 'nswe'})],
                                },
                            ),
                        ],
                    },
                )
            ],
        )
        self.ttk_style.configure(
            style,
            padding=(self.px(12), self.px(7), self.px(4), self.px(7)),
            fieldbackground=c['field'],
            foreground=c['ink'],
            selectbackground=c['field'],
            selectforeground=c['ink'],
            insertcolor=c['ink'],
        )
        self.ttk_style.map(
            style,
            fieldbackground=[('disabled', c['disabled_bg'])],
            foreground=[('disabled', c['disabled_ink'])],
            selectbackground=[('!focus', c['field']), ('focus', c['field'])],
            selectforeground=[('!focus', c['ink']), ('focus', c['ink'])],
        )

    def _scrollbar_styles(self, troughs):
        """Pill-shaped thumbs; each style's trough takes the colour of what is behind it."""
        c = self.colors
        thick = self.px(8)
        r = thick // 2
        length = 2 * r + self.px(16)
        for axis in ('Vertical', 'Horizontal'):
            vertical = axis == 'Vertical'
            w, h = (thick, length) if vertical else (length, thick)
            images = [
                self._image(assets.pill(w, h, colour)) for colour in (c['border'], c['muted'], c['accent'])
            ]
            thumb = f'{axis}.Scrollbar.e{self._theme_generation}.thumb'
            self.ttk_style.element_create(
                thumb,
                'image',
                images[0],
                ('pressed', images[2]),
                ('active', images[1]),
                border=(0, r, 0, r) if vertical else (r, 0, r, 0),
                sticky='ns' if vertical else 'we',
            )
            for prefix, trough in troughs.items():
                style = f'{prefix}{axis}.TScrollbar'
                self.ttk_style.layout(
                    style,
                    [
                        (
                            f'{axis}.Scrollbar.trough',
                            {
                                'sticky': 'nswe',
                                'children': [(thumb, {'sticky': 'ns' if vertical else 'we', 'expand': True})],
                            },
                        )
                    ],
                )
                self.ttk_style.configure(
                    style,
                    width=self.px(12),
                    troughcolor=trough,
                    background=trough,
                    bordercolor=trough,
                    lightcolor=trough,
                    darkcolor=trough,
                    gripcount=0,
                    relief='flat',
                    borderwidth=0,
                    arrowsize=self.px(12),
                )

    def _progress_style(self, style, parent):
        c = self.colors
        # Thin bars: a small middle, since the image must not be taller than the bar itself.
        trough = self._element(style + 'T', {'': (c['pale'], None)}, 5, parent, middle=2)
        bar = self._element(style + 'B', {'': (c['accent'], None)}, 5, c['pale'], kind='pbar', middle=2)
        self.ttk_style.layout(
            style,
            [(trough, {'sticky': 'nsew', 'children': [(bar, {'side': 'left', 'sticky': 'ns'})]})],
        )
        self.ttk_style.configure(style, thickness=self.px(10))

    # --- the theme itself ----------------------------------------------------
    def style(self):
        if not hasattr(self, '_icon_cache'):
            self._icon_cache = {}
        size = max(10, min(20, int(self.settings.get('font_size', 12))))
        self.dark_mode = resolve_dark(self.settings.get('theme', 'auto'))
        contrast = self.settings.get('high_contrast', False)
        # Seasonal colours follow the real date only; high contrast keeps its own strong colours.
        self.active_season = (
            None if contrast or self.settings.get('seasonal_themes_off', False) else seasons.season()
        )
        c = self.colors = seasonal_palette(
            palette_for(self.dark_mode, contrast), self.active_season, self.dark_mode
        )
        self._icon_cache.clear()
        self._theme_images = []
        self._theme_generation = getattr(self, '_theme_generation', 0) + 1
        try:
            self.ui_scale = max(1.0, self.root.winfo_fpixels('1i') / 96)
        except tk.TclError:
            self.ui_scale = 1.0
        self.root.configure(bg=c['bg'])
        if not hasattr(self, 'font_family'):
            self.font_family = pick_font_family(self.root)
        fonts = {
            'bodyfont': (size, 'normal'),
            'smallfont': (size - 1, 'normal'),
            'smallboldfont': (size - 1, 'bold'),
            'headingfont': (size + 2, 'bold'),
            'titlefont': (size + 9, 'bold'),
            'bigfont': (size + 3, 'normal'),
        }
        for attr, (pt, weight) in fonts.items():
            if hasattr(self, attr):
                getattr(self, attr).configure(size=pt, weight=weight)
            else:
                setattr(
                    self, attr, tkfont.Font(root=self.root, family=self.font_family, size=pt, weight=weight)
                )
        for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
            tkfont.nametofont(name, root=self.root).configure(family=self.font_family, size=size)

        st = self.ttk_style = ttk.Style(self.root)
        st.theme_use('clam')
        st.configure(
            '.',
            font=self.bodyfont,
            background=c['bg'],
            foreground=c['ink'],
            fieldbackground=c['field'],
            bordercolor=c['border'],
            lightcolor=c['bg'],
            darkcolor=c['bg'],
            troughcolor=c['pale'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            focuscolor=c['accent'],
        )
        bg, surface = c['bg'], c['surface']
        # Plain containers and text on the window background.
        st.configure('TFrame', background=bg)
        st.configure('TLabel', background=bg, foreground=c['ink'])
        st.configure('Title.TLabel', font=self.titlefont, foreground=c['ink'])
        st.configure('Section.TLabel', font=self.headingfont)
        st.configure('Sub.TLabel', foreground=c['muted'])
        st.configure('Small.TLabel', foreground=c['muted'], font=self.smallfont)
        st.configure('Warning.TLabel', foreground=c['look_ink'])
        st.configure('Credit.TLabel', font=self.headingfont, foreground=c['accent'])
        st.configure('CardCredit.TLabel', font=self.headingfont, foreground=c['accent'], background=surface)
        # Containers and text on cards.
        st.configure('Surface.TFrame', background=surface)
        for name, opts in {
            'Card.TLabel': {},
            'CardTitle.TLabel': {'font': self.headingfont},
            'CardBig.TLabel': {'font': self.bigfont},
            'CardStat.TLabel': {'font': self.titlefont},
            'CardSub.TLabel': {'foreground': c['muted']},
            'CardSmall.TLabel': {'foreground': c['muted'], 'font': self.smallfont},
            'CardAccent.TLabel': {'foreground': c['accent'], 'font': self.smallboldfont},
        }.items():
            st.configure(
                name,
                background=surface,
                foreground=opts.get('foreground', c['ink']),
                font=opts.get('font', self.bodyfont),
            )
        self._frame_style('Card.TFrame', surface, bg, 16, c['border'], padding=16)
        self._frame_style('CardSelected.TFrame', surface, bg, 16, c['accent'], padding=16)
        self._frame_style('Hero.TFrame', surface, bg, 20, c['border'], padding=24)
        self._frame_style('Field.TFrame', c['field'], surface, 10, c['border'], padding=6)
        self._frame_style('FieldFocus.TFrame', c['field'], surface, 10, c['accent'], padding=6)
        self._frame_style('ReadonlyField.TFrame', c['surface_alt'], surface, 10, padding=6)
        self._frame_style('Inset.TFrame', c['surface_alt'], surface, 12, padding=12)
        st.configure('Inset.TLabel', background=c['surface_alt'], foreground=c['ink'], font=self.bodyfont)
        st.configure('Card.TNotebook', background=surface, borderwidth=0)
        tab = self._element(
            'Card.TNotebook.Tab',
            {
                '': (c['surface_alt'], None),
                'selected': (c['pale'], None),
                'active': (c['hover'], None),
            },
            10,
            surface,
        )
        st.layout(
            'Card.TNotebook.Tab',
            [
                (
                    tab,
                    {
                        'sticky': 'nsew',
                        'children': [
                            (
                                'Notebook.padding',
                                {'sticky': 'nsew', 'children': [('Notebook.label', {'sticky': ''})]},
                            )
                        ],
                    },
                )
            ],
        )
        st.configure(
            'Card.TNotebook.Tab',
            padding=(self.px(16), self.px(7)),
            foreground=c['muted'],
            font=self.smallfont,
        )
        st.map(
            'Card.TNotebook.Tab',
            foreground=[('selected', c['ink'])],
            font=[('selected', self.smallboldfont)],
            expand=[('selected', (0, 0, 0, 0))],
        )
        st.configure('Card.TNotebook', tabmargins=(0, 0, 0, self.px(6)), tabposition='nw')
        # Tinted explanation boxes (inside cards) and their labels.
        for kind in ('ready', 'look', 'attention', 'queued'):
            tint, ink = c[f'{kind}_bg'], c[f'{kind}_ink']
            self._frame_style(f'{kind.title()}.TFrame', tint, surface, 12, padding=12)
            st.configure(f'{kind.title()}.TLabel', background=tint, foreground=ink, font=self.bodyfont)
            st.configure(
                f'{kind.title()}Strong.TLabel', background=tint, foreground=ink, font=self.smallboldfont
            )
            self._button_style(
                f'{kind.title()}.TButton',
                tint,
                tint,
                ink,
                c['surface_alt'],
                c['pale'],
                radius=10,
                padding=(10, 4),
            )
        # Status badges (pills with an icon).
        for kind in BADGE_ICONS:
            if kind == 'working':
                tint, ink = c['pale'], c['accent']
            else:
                tint, ink = c[f'{kind}_bg'], c[f'{kind}_ink']
            self._label_box_style(f'Badge.{kind}.TLabel', tint, surface, ink, 11)
        # Toasts.
        self._frame_style('Toast.TFrame', c['toast_bg'], bg, 14, padding=12)
        st.configure('Toast.TLabel', background=c['toast_bg'], foreground=c['toast_ink'], font=self.bodyfont)
        self._button_style(
            'Toast.TButton',
            c['toast_bg'],
            c['toast_bg'],
            c['toast_action'],
            c['toast_bg'],
            c['toast_bg'],
            radius=8,
            padding=(10, 4),
        )
        # Buttons, on the window background and on cards.
        for prefix, parent in (('', bg), ('Card', surface)):
            self._button_style(
                f'{prefix}TButton' if not prefix else f'{prefix}.TButton',
                parent,
                c['pale'],
                c['ink'],
                c['hover'],
                c['pressed'],
            )
            self._button_style(
                f'{prefix}Primary.TButton',
                parent,
                c['accent'],
                c['accent_ink'],
                c['accent_hover'],
                c['accent_pressed'],
            )
            self._button_style(
                f'{prefix}Ghost.TButton', parent, parent, c['ink'], c['hover'], c['pressed'], padding=(12, 8)
            )
            self._button_style(
                f'{prefix}Icon.TButton',
                parent,
                parent,
                c['ink'],
                c['hover'],
                c['pressed'],
                radius=10,
                padding=(8, 8),
            )
            self._button_style(
                f'{prefix}Link.TButton', parent, parent, c['accent'], parent, parent, padding=(2, 2)
            )
            self._entry_style(f'{prefix}.TEntry' if prefix else 'TEntry', parent)
            self._switch_style(f'{prefix}Switch.TCheckbutton', parent)
        # Small pill buttons: wildcard chips and secondary actions in dense panels.
        self._button_style(
            'CardChip.TButton',
            surface,
            c['pale'],
            c['ink'],
            c['hover'],
            c['pressed'],
            radius=12,
            padding=(9, 5),
        )
        st.configure('CardChip.TButton', width=0)  # as wide as the words, not the default 11 letters
        self._button_style(
            'Nav.TButton', bg, bg, c['ink'], c['hover'], c['pressed'], radius=10, padding=(14, 9)
        )
        self._button_style(
            'NavActive.TButton', bg, c['pale'], c['ink'], c['pale'], c['pale'], radius=10, padding=(14, 9)
        )
        st.configure('Nav.TButton', anchor='w')
        st.configure('NavActive.TButton', anchor='w', font=self.smallboldfont)
        self._button_style(
            'Hero.TButton',
            surface,
            c['accent'],
            c['accent_ink'],
            c['accent_hover'],
            c['accent_pressed'],
            radius=14,
            padding=(26, 13),
        )
        st.configure('Hero.TButton', font=self.headingfont)
        self._progress_style('Horizontal.TProgressbar', bg)
        self._progress_style('Card.Horizontal.TProgressbar', surface)
        # Remaining classic widgets, recoloured.
        st.configure('TNotebook', background=bg, borderwidth=0, tabmargins=(0, 0, 0, self.px(6)))
        st.configure(
            'TNotebook.Tab',
            padding=(self.px(14), self.px(8)),
            background=bg,
            foreground=c['muted'],
            borderwidth=0,
        )
        st.map(
            'TNotebook.Tab',
            background=[('selected', c['pale']), ('active', c['hover'])],
            foreground=[('selected', c['ink'])],
        )
        self._combobox_style('TCombobox', surface)
        for kind, parent in (
            ('TRadiobutton', bg),
            ('Card.TRadiobutton', surface),
            ('TCheckbutton', bg),
            ('Card.TCheckbutton', surface),
        ):
            self._choice_style(kind, parent, radio=kind.endswith('TRadiobutton'))
        st.configure(
            'TMenubutton',
            padding=(self.px(10), self.px(8)),
            background=bg,
            borderwidth=0,
            arrowcolor=c['accent'],
        )
        st.map('TMenubutton', background=[('active', c['hover']), ('disabled', bg)])
        # The "⋯" already says "more": no extra dropdown arrow next to it.
        st.layout(
            'TMenubutton',
            [
                (
                    'Menubutton.border',
                    {
                        'sticky': 'nswe',
                        'children': [
                            (
                                'Menubutton.padding',
                                {'sticky': 'nswe', 'children': [('Menubutton.label', {'sticky': ''})]},
                            )
                        ],
                    },
                )
            ],
        )
        st.configure('TSeparator', background=c['border'])
        self._scrollbar_styles(
            {'': bg, 'Surface.': surface, 'Field.': c['field'], 'Inset.': c['surface_alt']}
        )
        st.configure('TPanedwindow', background=bg)
        st.configure('Sash', sashthickness=self.px(6), gripcount=0)
        for key, value in [
            ('font', self.bodyfont),
            ('background', c['field']),
            ('foreground', c['ink']),
            ('selectBackground', c['select']),
            ('selectForeground', c['ink']),
        ]:
            self.root.option_add('*TCombobox*Listbox.' + key, value)
        for key, value in [
            ('background', c['surface']),
            ('foreground', c['ink']),
            ('activeBackground', c['select']),
            ('activeForeground', c['ink']),
            ('disabledForeground', c['disabled_ink']),
            ('font', self.bodyfont),
            ('relief', 'flat'),
        ]:
            self.root.option_add('*Menu.' + key, value)
        for t in self.text_widgets[:]:
            if t.winfo_exists():
                self.apply_text_style(t)
            else:
                self.text_widgets.remove(t)
        if hasattr(self, 'on_theme_changed'):
            self.on_theme_changed()

    def watch_system_theme(self):
        """In "Automático", follow the computer when it switches between light and dark."""
        if self.settings.get('theme', 'auto') == 'auto' and not getattr(self, 'closed', False):
            if resolve_dark('auto') != getattr(self, 'dark_mode', False):
                self.style()
        if not getattr(self, 'closed', False):
            self.theme_watch_id = self.root.after(5000, self.watch_system_theme)

    CARD_PADDING = {
        'Card.TFrame': 16,
        'CardSelected.TFrame': 16,
        'Hero.TFrame': 24,
        'Field.TFrame': 6,
        'FieldFocus.TFrame': 6,
        'ReadonlyField.TFrame': 6,
        'Inset.TFrame': 12,
        'Toast.TFrame': (16, 10),
        'Look.TFrame': (14, 10),
        'Ready.TFrame': (14, 10),
        'Attention.TFrame': (14, 10),
        'Queued.TFrame': (14, 10),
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
