"""The ttk styles of the whole app, built in named steps from the current palette.

``style()`` runs at start-up and whenever the theme, text size, high contrast or season changes.
"""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Literal

from receitas.domain import seasons
from receitas.ui.redraw import batched
from receitas.ui.state import AppBase
from receitas.ui.system_theme import resolve_dark
from receitas.ui.theme.elements import LINE_MIDDLE
from receitas.ui.theme.palette import BADGE_ICONS, mix_colour, palette_for, pick_font_family, seasonal_palette


class StylesMixin(AppBase):
    """Builds every ttk style from the current palette (see ``style()``)."""

    def style(self) -> None:
        # Every colour and font changes at once: on Windows the window is repainted once, not
        # piece by piece (see ui/redraw.py).
        with batched(self.root):
            self._apply_style()
        self.recolor_icon()
        self.frame_theme_all()  # Windows' title bars too (white over a dark window otherwise)

    def _apply_style(self) -> None:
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
        self._box_cache = {}  # rounded shapes drawn for this theme (see ``_box``)
        self._theme_generation = getattr(self, '_theme_generation', 0) + 1
        try:
            self.ui_scale = max(1.0, self.root.winfo_fpixels('1i') / 96)
        except tk.TclError:
            self.ui_scale = 1.0
        self.root.configure(bg=c['bg'])
        if not hasattr(self, 'font_family'):
            self.font_family = pick_font_family(self.root)
            self._keep_fonts_open()
        fonts: dict[str, tuple[int, Literal['normal', 'bold']]] = {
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
            space=self.px(6),  # between a button's icon and its words, at every text size
        )
        self._text_styles()
        self._card_styles()
        self._tint_styles()
        self._toast_styles()
        self._button_styles()
        self._control_styles()
        self._option_database()
        for t in self.text_widgets[:]:
            if t.winfo_exists():
                self.apply_text_style(t)
            else:
                self.text_widgets.remove(t)
        if hasattr(self, 'on_theme_changed'):
            self.on_theme_changed()

    def _keep_fonts_open(self) -> None:
        """Hold Tk's standard fonts for as long as the program runs.

        Tk opens a font when the first widget uses it and drops it with the last one. Every plain
        label starts with the standard font before it is given ours, so each one (every row of a
        menu, of a list, of a tip) opened that font from the disk again: some 1.4 ms instead of 0.01.
        """
        self._font_keepers = [
            tk.Label(self.root, font=name) for name in ('TkDefaultFont', 'TkTextFont', 'TkFixedFont')
        ]

    def _text_styles(self) -> None:
        """Plain containers and text on the window background."""
        c, st = self.colors, self.ttk_style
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

    def _card_styles(self) -> None:
        """Containers, text and tabs on cards."""
        c, st = self.colors, self.ttk_style
        bg, surface = c['bg'], c['surface']
        # Containers and text on cards.
        st.configure('Surface.TFrame', background=surface)
        card_labels: dict[str, dict[str, Any]] = {
            'Card.TLabel': {},
            'CardTitle.TLabel': {'font': self.headingfont},
            'CardBig.TLabel': {'font': self.bigfont},
            'CardStat.TLabel': {'font': self.titlefont},
            'CardSub.TLabel': {'foreground': c['muted']},
            'CardSmall.TLabel': {'foreground': c['muted'], 'font': self.smallfont},
            'CardAccent.TLabel': {'foreground': c['accent'], 'font': self.smallboldfont},
        }
        for name, opts in card_labels.items():
            st.configure(
                name,
                background=surface,
                foreground=opts.get('foreground', c['ink']),
                font=opts.get('font', self.bodyfont),
            )
        # Cards rest on the window with a soft edge under them (none in high contrast: only clear lines).
        edge = hover_edge = None
        if not self.settings.get('high_contrast', False):
            shade = '#000000' if self.dark_mode else c['ink']
            edge, hover_edge = (
                mix_colour(bg, shade, amount) for amount in ((0.32, 0.5) if self.dark_mode else (0.06, 0.12))
            )
        self._frame_style('Card.TFrame', surface, bg, 16, c['border'], padding=16, lift=edge)
        self._frame_style('CardSelected.TFrame', surface, bg, 16, c['accent'], padding=16, lift=hover_edge)
        # Pointer over a card: the border warms toward the accent (one style swap, nothing redrawn per frame).
        self._frame_style(
            'CardHover.TFrame',
            surface,
            bg,
            16,
            mix_colour(c['border'], c['accent'], 0.45),
            padding=16,
            lift=hover_edge,
        )
        self._frame_style('Hero.TFrame', surface, bg, 20, c['border'], padding=24, lift=edge)
        self._frame_style('Field.TFrame', c['field'], surface, 10, c['border'], padding=6)
        self._frame_style('FieldFocus.TFrame', c['field'], surface, 10, c['accent'], padding=6)
        self._frame_style('ReadonlyField.TFrame', c['surface_alt'], surface, 10, padding=6)
        self._frame_style('Inset.TFrame', c['surface_alt'], surface, 12, padding=12)
        st.configure('Inset.TLabel', background=c['surface_alt'], foreground=c['ink'], font=self.bodyfont)
        st.configure(
            'InsetSmall.TLabel', background=c['surface_alt'], foreground=c['muted'], font=self.smallfont
        )
        st.configure('InsetRow.TFrame', background=c['surface_alt'])  # a plain row inside an inset box
        st.configure(  # no box around the page: the card is the box
            'Card.TNotebook',
            background=surface,
            borderwidth=0,
            bordercolor=surface,
            lightcolor=surface,
            darkcolor=surface,
        )
        tab = self._element(
            'Card.TNotebook.Tab',
            {
                '': (c['surface_alt'], None),
                'selected': (c['pale'], None),
                'active': (c['hover'], None),
            },
            10,
            surface,
            tall=LINE_MIDDLE,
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
            padding=[('selected', (self.px(16), self.px(7)))],  # the chosen tab keeps its size
        )
        st.configure('Card.TNotebook', tabmargins=(0, 0, 0, self.px(6)), tabposition='nw')

    def _tint_styles(self) -> None:
        """Tinted explanation boxes and the status badges."""
        c, st = self.colors, self.ttk_style
        surface = c['surface']
        # Tinted explanation boxes (inside cards) and their labels.
        for kind in ('ready', 'look', 'attention', 'queued'):
            tint, ink = c[f'{kind}_bg'], c[f'{kind}_ink']
            self._frame_style(f'{kind.title()}.TFrame', tint, surface, 12, padding=12)
            self._frame_style(f'Window.{kind.title()}.TFrame', tint, c['bg'], 12, padding=12)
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
        # Reassuring pills ("100% gratuito") and the names of buttons she'll see on another website,
        # drawn like small buttons so she recognises them there. On the window and on cards.
        for prefix, parent, fill in (('', c['bg'], c['surface']), ('Card', surface, c['surface_alt'])):
            self._label_box_style(
                f'{prefix}Free.TLabel', c['ready_bg'], parent, c['ready_ink'], 11, font=self.smallboldfont
            )
            self._label_box_style(
                f'{prefix}SiteButton.TLabel',
                fill,
                parent,
                c['ink'],
                8,
                padding=(8, 2),
                font=self.smallboldfont,
            )

    def _toast_styles(self) -> None:
        """Toasts."""
        c, st = self.colors, self.ttk_style
        bg = c['bg']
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

    def _button_styles(self) -> None:
        """Buttons (on the window and on cards), pill chips and progress bars."""
        c, st = self.colors, self.ttk_style
        bg, surface = c['bg'], c['surface']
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
                f'{prefix}Danger.TButton',
                parent,
                c['danger'],
                c['danger_ink'],
                c['danger_hover'],
                c['danger_pressed'],
            )
            self._button_style(
                f'{prefix}Ghost.TButton', parent, parent, c['ink'], c['hover'], c['pressed'], padding=(12, 8)
            )
            # As wide as its words: with nothing drawn around it, extra room looks like a wrong margin.
            st.configure(f'{prefix}Ghost.TButton', width=0)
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
            # The small "?" beside a title: never taller than the title it sits next to.
            self._button_style(
                f'{prefix}Tip.TButton',
                parent,
                parent,
                c['ink'],
                c['hover'],
                c['pressed'],
                radius=8,
                padding=(3, 3),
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
        # The day under the title: close to the title's own left edge, not a button's width away.
        self._button_style(
            'Day.TButton', bg, bg, c['ink'], c['hover'], c['pressed'], radius=9, padding=(6, 4)
        )
        # Buttons with an arrow: "Down" opens something right below, "Next" goes to another place in
        # the program, "Out" opens the browser.
        for base in ('Ghost.TButton', 'Day.TButton', 'CardChip.TButton'):
            self._pointing_style('Down', base, 'chevron_down')
        for base in ('Link.TButton', 'CardLink.TButton'):
            self._pointing_style('Next', base, 'chevron_right')
        for base in ('Link.TButton', 'CardLink.TButton', 'Primary.TButton'):
            self._pointing_style('Out', base, 'external')
        self._progress_style('Horizontal.TProgressbar', bg)
        self._progress_style('Card.Horizontal.TProgressbar', surface)

    def _control_styles(self) -> None:
        """Selectors, number boxes, option buttons, check boxes, scrollbars."""
        c, st = self.colors, self.ttk_style
        bg, surface = c['bg'], c['surface']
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
        self._combobox_style('Window.TCombobox', bg)  # straight on the window, not on a card
        for kind, parent in (
            ('TRadiobutton', bg),
            ('Card.TRadiobutton', surface),
            ('TCheckbutton', bg),
            ('Card.TCheckbutton', surface),
        ):
            self._choice_style(kind, parent, radio=kind.endswith('TRadiobutton'))
        self._spinbox_style('TSpinbox', bg)
        st.configure('TSeparator', background=c['border'])
        self._scrollbar_styles(
            {'': bg, 'Surface.': surface, 'Field.': c['field'], 'Inset.': c['surface_alt']}
        )
        st.configure('TPanedwindow', background=bg)
        st.configure('Sash', sashthickness=self.px(6), gripcount=0)

    def _option_database(self) -> None:
        """Colours for the classic Tk parts ttk does not style (combobox lists, menus)."""
        c = self.colors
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

    def watch_system_theme(self) -> None:
        """In "Automático", follow the computer when it switches between light and dark."""
        if self.settings.get('theme', 'auto') == 'auto' and not getattr(self, 'closed', False):
            if resolve_dark('auto') != getattr(self, 'dark_mode', False):
                self.style()
        if not getattr(self, 'closed', False):
            self.root.after(5000, self.watch_system_theme)
