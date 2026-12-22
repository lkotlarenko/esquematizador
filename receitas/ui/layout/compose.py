"""The paste card: the text box for the e-mail, its placeholder and how it fits small windows."""

import tkinter as tk
from tkinter import ttk

from receitas.ui.state import AppBase
from receitas.ui.textfit import wrap_with


class ComposeMixin(AppBase):
    """The paste card: the text box for the e-mail, its placeholder and how it fits small windows."""

    # The big paste box shrinks on short screens so the three welcome steps stay visible. The two
    # limits are far apart on purpose: changing the box's height changes the window's wanted
    # height, and with one single limit the two could chase each other forever.
    SHORT_BELOW = 720
    ROOMY_FROM = 840

    # --- paste card ------------------------------------------------------
    def _build_compose(self, parent: tk.Misc) -> None:
        card = self.card(parent, 'Hero.TFrame')
        self.compose = card
        card.pack(fill='x')
        # Both wrap to the card (a long greeting at large text never runs off the edge).
        self.compose_title = wrap_with(
            ttk.Label(card, style='CardTitle.TLabel', justify='left'), card, inset=self.px(52)
        )
        self.compose_hint = wrap_with(
            ttk.Label(
                card,
                text='Pode colar o e-mail inteiro: eu encontro os vídeos e ignoro os links repetidos.',
                style='CardSub.TLabel',
                justify='left',
            ),
            card,
            inset=self.px(52),
        )
        self.compose_field = ttk.Frame(card, style='Surface.TFrame')
        self.input = self.textbox(self.compose_field, height=4, scroll=False)
        self.placeholder = ttk.Label(
            self.input.container, text='Clique aqui e aperte Ctrl+V para colar…', style='Placeholder.TLabel'
        )
        self.placeholder.bind('<Button-1>', lambda e: self.input.focus_set())
        for sequence in ('<KeyRelease>', '<FocusIn>', '<FocusOut>', '<<Paste>>'):
            self.input.bind(sequence, lambda e: self.root.after_idle(self.update_placeholder), add='+')
        self.compose_bar = ttk.Frame(card, style='Surface.TFrame')
        self.mode_text = tk.StringVar()
        self.mode_label = ttk.Label(self.compose_bar, textvariable=self.mode_text, style='CardSmall.TLabel')
        # The hint wraps into whatever the two buttons leave (large text, a small screen).
        wrap_with(self.mode_label, self.mode_label, minimum=self.px(120))
        self.runbtn = ttk.Button(
            self.compose_bar,
            text='Buscar receitas',
            style='Hero.TButton',
            compound='left',
            command=self.process,
        )
        self.pastebtn = ttk.Button(
            self.compose_bar,
            text='Colar do e-mail',
            style='CardGhost.TButton',
            compound='left',
            command=self.paste,
        )
        self.compose_mode: bool | None = None
        self.arrange_compose(compact=False)

    def roomy_input_lines(self, height: int | None = None) -> int:
        height = self.root.winfo_height() if height is None else height
        current = int(self.input.cget('height')) if hasattr(self, 'input') else 6
        if height <= 1:
            return current
        if height < self.px(self.SHORT_BELOW):
            return 3
        if height >= self.px(self.ROOMY_FROM):
            return 6
        return current  # in between: keep whatever it is now

    def fit_compose(self, event: tk.Event) -> None:
        if event.widget is self.root and self.compose_mode is False:
            lines = self.roomy_input_lines(event.height)
            if int(self.input.cget('height')) != lines:
                self.input.configure(height=lines)

    def arrange_compose(self, compact: bool) -> None:
        """Big welcoming card when the day is empty; a single slim row once recipes exist."""
        if compact == self.compose_mode:
            return
        self.compose_mode = compact
        px = self.px
        for widget in (
            self.compose_title,
            self.compose_hint,
            self.compose_field,
            self.compose_bar,
            self.mode_label,
            self.runbtn,
            self.pastebtn,
        ):
            widget.pack_forget()
        if compact:
            self.compose.configure(padding=(px(16), px(12)))
            self.compose_bar.pack(side='right', padx=(px(12), 0))
            self.compose_field.pack(side='left', fill='x', expand=True)
            self.input.configure(height=1)
            self.runbtn.configure(style='CardPrimary.TButton')
            self.runbtn.pack(side='right')
            self.pastebtn.pack(side='right', padx=(0, px(6)))
        else:
            self.compose.configure(padding=px(24))
            self.compose_title.pack(anchor='w')
            self.compose_hint.pack(anchor='w', pady=(px(2), px(12)))
            self.compose_field.pack(fill='x')
            self.compose_bar.pack(fill='x', pady=(px(14), 0))
            self.input.configure(height=self.roomy_input_lines())
            self.runbtn.configure(style='Hero.TButton')
            # Buttons first, so the packer gives them their room before the hint's words.
            self.runbtn.pack(side='right')
            self.pastebtn.pack(side='right', padx=(0, px(10)))
            self.mode_label.pack(side='left', fill='x', expand=True, padx=(0, px(12)))
        self.root.after_idle(self.update_placeholder)

    def update_placeholder(self) -> None:
        try:
            empty = not self.input.get('1.0', 'end-1c').strip()
        except tk.TclError:
            return
        if empty and self.root.focus_get() is not self.input:
            self.placeholder.place(x=self.px(6), y=self.px(4))  # exactly where the typing starts
        else:
            self.placeholder.place_forget()
