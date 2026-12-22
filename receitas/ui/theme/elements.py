"""Pillow-drawn ttk elements: rounded cards, buttons, fields, check boxes, selectors, scrollbars.

Every shape is an image made once per theme and display scale and used as a 9-slice ttk element,
so the classic Tk widgets keep working underneath. Nothing here is redrawn per animation frame.
"""

from typing import Any

from PIL import Image, ImageTk

from receitas.ui import assets
from receitas.ui.state import AppBase

# ttk paints a rounded box by copying its flat middle tile over and over to fill the widget. On
# Windows every card is repainted while the list scrolls, and each copy costs: a 200 px middle
# made scrolling about a third faster than 48 px (3.10 measurements; 2 px was very slow).
BOX_MIDDLE = 200
LINE_MIDDLE = 32  # the same for things one line tall (buttons, fields, badges): a fifth of the memory
DRAWN_MIDDLE = 16  # the part actually drawn; widening it afterwards is an exact pixel copy
CHEVRON = 16  # every arrow in the program is this size (at 100 %)
_DRAWN: dict[tuple[object, ...], Image.Image] = {}  # the shapes already drawn, by shape and colours


class ElementsMixin(AppBase):
    """Builds the Pillow-drawn ttk elements (rounded boxes for each state)."""

    def _image(self, pil: Image.Image) -> ImageTk.PhotoImage:
        photo = ImageTk.PhotoImage(pil, master=self.root)
        self._theme_images.append(photo)
        return photo

    def _box(
        self,
        fill: str,
        parent: str,
        radius: float,
        outline: str | None = None,
        width: int = 1,
        middle: int | None = None,
        lift: str | None = None,
        tall: int | None = None,
    ) -> tuple[ImageTk.PhotoImage, int]:
        """A 9-slice rounded box image, with the parent colour baked into the corners.

        ttk *tiles* the middle of the image to fill the widget. A roomy middle keeps that
        to a few dozen copies per redraw (a 2 px middle made Windows redraws very slow).

        ``lift`` is the colour of a soft edge under the box, part of the same picture (so a raised
        card costs nothing more to paint than a flat one). ``tall`` is the height of the flat middle,
        for things that are never tall.
        """
        r = self.px(radius)
        middle = BOX_MIDDLE if middle is None else middle
        tall = middle if tall is None else tall
        # Many styles share the same shape and colours: draw each one once per theme.
        key = (fill, parent, r, outline, width, middle, lift, tall)
        cached = self._box_cache.get(key)
        if cached is not None:
            return cached
        depth = self.px(2) if lift else 0
        border = r + 2 + depth
        img = _DRAWN.get(key)
        if img is None:
            # Drawn small (smoothing the corners is the costly part), then the flat middle is widened.
            drawn = min(middle, tall, DRAWN_MIDDLE)
            size = 2 * border + drawn
            img = assets.rounded(size, size, 0, parent)
            if lift:
                img.alpha_composite(assets.rounded(size, size - depth, r, lift), (0, depth))
            img.alpha_composite(assets.rounded(size, size - depth, r, fill, outline, width))
            img = img.convert('RGB')  # nothing see-through: a plain, faster copy on Windows
            if len(_DRAWN) > 1200:
                _DRAWN.clear()
            _DRAWN[key] = img  # kept small, across themes: switching back and forth draws nothing again
        img = assets.widen_middle(img, border, middle, tall)
        self._box_cache[key] = result = (self._image(img), border)
        return result

    def _element(
        self,
        name: str,
        states: dict[str, tuple[str, str | None]],
        radius: float,
        parent: str,
        sticky: str = 'nsew',
        kind: str | None = None,
        middle: int | None = None,
        lift: str | None = None,
        tall: int | None = None,
    ) -> str:
        """Create a uniquely named image element; ``states`` maps ttk state specs to (fill, outline)."""
        # ttk finds some parts by the last name segment (a progress bar's fill must end in 'pbar').
        element = f'{name}.e{self._theme_generation}' + (f'.{kind}' if kind else '')
        images: dict[str, ImageTk.PhotoImage] = {}
        border = 0
        for spec, (fill, outline) in states.items():
            images[spec], border = self._box(
                fill, parent, radius, outline, middle=middle, lift=lift, tall=tall
            )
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
        self,
        style: str,
        parent: str,
        fill: str,
        ink: str,
        hover: str,
        pressed: str,
        radius: float = 12,
        padding: tuple[float, float] = (16, 9),
        outline: str | None = None,
    ) -> None:
        c = self.colors
        element = self._element(
            style,
            {
                '': (fill, outline),
                'disabled': (c['disabled_bg'] if fill != parent else parent, None),
                # The keyboard focus ring stays visible while the pointer is over or pressing it.
                'pressed focus': (pressed, c['accent']),
                'pressed': (pressed, outline),
                'active focus': (hover, c['accent']),
                'active': (hover, outline),
                'focus': (fill, c['accent']),
            },
            radius,
            parent,
            tall=LINE_MIDDLE,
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
        x, y = self.px(padding[0]), self.px(padding[1])
        st.configure(style, padding=(x, y), foreground=ink, anchor='center')
        # Pressed: the label sinks by one pixel; the total padding (and the button's size) stays the same.
        sink = 1 if y > 1 else 0
        st.map(
            style,
            foreground=[('disabled', c['disabled_ink'])],
            padding=[('pressed', (x, y + sink, x, y - sink))],
        )

    def _frame_style(
        self,
        style: str,
        fill: str,
        parent: str,
        radius: float,
        outline: str | None = None,
        padding: float = 16,
        lift: str | None = None,
    ) -> None:
        element = self._element(style, {'': (fill, outline)}, radius, parent, lift=lift)
        self.ttk_style.layout(style, [(element, {'sticky': 'nsew'})])
        self.ttk_style.configure(style, padding=self.px(padding), background=fill)

    def _label_box_style(
        self,
        style: str,
        fill: str,
        parent: str,
        ink: str,
        radius: float,
        padding: tuple[float, float] = (10, 4),
        font: Any = None,
    ) -> None:
        element = self._element(style, {'': (fill, None)}, radius, parent, tall=LINE_MIDDLE)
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

    def _entry_style(self, style: str, parent: str) -> None:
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
            tall=LINE_MIDDLE,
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

    def _switch_style(self, style: str, parent: str) -> None:
        c = self.colors
        w, h = self.px(42), self.px(24)

        def img(on: bool, active: bool = False) -> ImageTk.PhotoImage:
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

    def _choice_style(self, style: str, parent: str, radio: bool = False) -> None:
        """Rounded check boxes and round option buttons (Pillow-drawn once per theme and size)."""
        c = self.colors
        size = self.px(18)

        gap = self.px(8)  # room between the box and its text, part of the picture itself

        def img(on: bool, hover: bool = False, disabled: bool = False) -> ImageTk.PhotoImage:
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

    def _pointing_style(self, prefix: str, base: str, icon: str) -> None:
        """``prefix.base``: the ``base`` button with an arrow after its words.

        The arrow belongs to the style (not to each button), so it always has the same size, line and
        spacing, fades when the button is disabled and follows the theme by itself.
        """
        c, st = self.colors, self.ttk_style
        style = f'{prefix}.{base}'
        ink = str(st.lookup(base, 'foreground'))
        x, y = (int(str(p)) for p in st.tk.splitlist(st.lookup(base, 'padding')))
        gap, size = self.px(6), self.px(CHEVRON)
        arrow = f'{style}.e{self._theme_generation}.pointer'
        st.element_create(
            arrow,
            'image',
            self.icon(icon, CHEVRON, c['muted'] if ink == c['ink'] else ink),
            ('disabled', self.icon(icon, CHEVRON, c['disabled_ink'])),
            ('active', self.icon(icon, CHEVRON, ink)),
            sticky='',
            padding=(0, 0, x, 0),
            width=size + x,
            height=size,
        )
        ((box, options),) = st.layout(base)
        st.layout(
            style,
            [
                (
                    box,
                    {**options, 'children': [(arrow, {'side': 'right', 'sticky': ''}), *options['children']]},
                )
            ],
        )
        sink = 1 if y > 1 else 0
        st.configure(style, padding=(x, y, gap, y), width=0)  # the arrow stays beside the words
        st.map(style, padding=[('pressed', (x, y + sink, gap, y - sink))])

    def _spinbox_style(self, style: str, parent: str) -> None:
        """A number box whose two arrows are the program's own, one above the other."""
        c = self.colors
        field = self._element(
            style + '.Field',
            {
                '': (c['field'], c['border']),
                'focus': (c['field'], c['accent']),
                'disabled': (c['disabled_bg'], c['border']),
            },
            10,
            parent,
            tall=LINE_MIDDLE,
        )
        size, cut = self.px(CHEVRON), self.px(3)
        arrows = []
        for name, icon in (('uparrow', 'chevron_up'), ('downarrow', 'chevron_down')):
            pictures = [
                self._image(assets.icon(icon, size, colour).crop((0, cut, size, size - cut)))
                for colour in (c['muted'], c['disabled_ink'], c['accent'])
            ]
            element = f'{style}.e{self._theme_generation}.{name}'
            self.ttk_style.element_create(
                element,
                'image',
                pictures[0],
                ('disabled', pictures[1]),
                ('active', pictures[2]),
                sticky='',
                padding=(0, 0, self.px(10), 0),
                width=size + self.px(10),
                height=size - 2 * cut,
            )
            arrows.append((element, {'side': 'top' if name == 'uparrow' else 'bottom', 'sticky': 'e'}))
        self.ttk_style.layout(
            style,
            [
                (
                    field,
                    {
                        'sticky': 'nswe',
                        'children': [
                            ('null', {'side': 'right', 'sticky': '', 'children': arrows}),
                            (
                                'Spinbox.padding',
                                {'sticky': 'nswe', 'children': [('Spinbox.textarea', {'sticky': 'nswe'})]},
                            ),
                        ],
                    },
                )
            ],
        )
        self.ttk_style.configure(
            style,
            padding=(self.px(12), self.px(8), self.px(4), self.px(8)),
            foreground=c['ink'],
            fieldbackground=c['field'],
            insertcolor=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
        )

    def _combobox_style(self, style: str, parent: str) -> None:
        """A rounded selector with the program's own arrow (no square arrow box)."""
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
            tall=LINE_MIDDLE,
        )
        size = self.px(CHEVRON)
        arrow = f'{style}.e{self._theme_generation}.downarrow'
        self.ttk_style.element_create(
            arrow,
            'image',
            self.icon('chevron_down', CHEVRON, c['muted']),
            ('disabled', self.icon('chevron_down', CHEVRON, c['disabled_ink'])),
            ('active', self.icon('chevron_down', CHEVRON, c['accent'])),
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

    def _scrollbar_styles(self, troughs: dict[str, str]) -> None:
        """Pill-shaped thumbs; each style's trough takes the colour of what is behind it.

        When everything already fits, the thumb is invisible (its place stays, so nothing moves).
        """
        c = self.colors
        thick = self.px(8)
        r = thick // 2
        length = 2 * r + self.px(16)
        for axis in ('Vertical', 'Horizontal'):
            vertical = axis == 'Vertical'
            w, h = (thick, length) if vertical else (length, thick)
            made: dict[str, str] = {}  # one thumb for each colour behind it
            for prefix, trough in troughs.items():
                thumb = made.get(trough)
                if thumb is None:
                    thumb = made[trough] = f'{axis}{len(made)}.Scrollbar.e{self._theme_generation}.thumb'
                    images = [
                        self._image(assets.long_pill(w, h, colour, trough, BOX_MIDDLE))
                        for colour in (c['border'], c['muted'], c['accent'], trough)
                    ]
                    self.ttk_style.element_create(
                        thumb,
                        'image',
                        images[0],
                        ('disabled', images[3]),
                        ('pressed', images[2]),
                        ('active', images[1]),
                        border=(0, r, 0, r) if vertical else (r, 0, r, 0),
                        sticky='ns' if vertical else 'we',
                        width=w,  # the picture is longer than the shortest thumb
                        height=h,
                    )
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

    def _progress_style(self, style: str, parent: str) -> None:
        c = self.colors
        # Thin bars: a small middle, since the image must not be taller than the bar itself.
        trough = self._element(style + 'T', {'': (c['pale'], None)}, 5, parent, middle=2)
        bar = self._element(style + 'B', {'': (c['accent'], None)}, 5, c['pale'], kind='pbar', middle=2)
        self.ttk_style.layout(
            style,
            [(trough, {'sticky': 'nsew', 'children': [(bar, {'side': 'left', 'sticky': 'ns'})]})],
        )
        self.ttk_style.configure(style, thickness=self.px(10))
