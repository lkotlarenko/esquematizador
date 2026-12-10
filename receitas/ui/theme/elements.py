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
DRAWN_MIDDLE = 16  # the part actually drawn; widening it afterwards is an exact pixel copy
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
    ) -> tuple[ImageTk.PhotoImage, int]:
        """A 9-slice rounded box image, with the parent colour baked into the corners.

        ttk *tiles* the middle of the image to fill the widget. A roomy middle keeps that
        to a few dozen copies per redraw (a 2 px middle made Windows redraws very slow).
        """
        r = self.px(radius)
        middle = BOX_MIDDLE if middle is None else middle
        # Many styles share the same shape and colours: draw each one once per theme.
        key = (fill, parent, r, outline, width, middle)
        cached = self._box_cache.get(key)
        if cached is not None:
            return cached
        img = _DRAWN.get(key)
        if img is None:
            # Drawn small (smoothing the corners is the costly part), then the flat middle is widened.
            drawn = min(middle, DRAWN_MIDDLE)
            size = 2 * r + 4 + drawn
            img = assets.rounded(size, size, 0, parent)
            img.alpha_composite(assets.rounded(size, size, r, fill, outline, width))
            if middle > drawn:
                img = assets.widen_middle(img, r + 2, middle)
            if len(_DRAWN) > 1200:
                _DRAWN.clear()
            _DRAWN[key] = img  # kept across themes: switching back and forth draws nothing again
        self._box_cache[key] = result = (self._image(img), r + 2)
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
    ) -> str:
        """Create a uniquely named image element; ``states`` maps ttk state specs to (fill, outline)."""
        # ttk finds some parts by the last name segment (a progress bar's fill must end in 'pbar').
        element = f'{name}.e{self._theme_generation}' + (f'.{kind}' if kind else '')
        images: dict[str, ImageTk.PhotoImage] = {}
        border = 0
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
    ) -> None:
        element = self._element(style, {'': (fill, outline)}, radius, parent)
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

    def _combobox_style(self, style: str, parent: str) -> None:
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

    def _scrollbar_styles(self, troughs: dict[str, str]) -> None:
        """Pill-shaped thumbs; each style's trough takes the colour of what is behind it."""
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
                        for colour in (c['border'], c['muted'], c['accent'])
                    ]
                    self.ttk_style.element_create(
                        thumb,
                        'image',
                        images[0],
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
