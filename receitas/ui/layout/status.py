"""The cards above the list: progress while recipes are fetched, the summary after, and the first-day welcome."""

import tkinter as tk
from tkinter import ttk

from receitas.ui.charts import ProgressBar, Spinner
from receitas.ui.state import AppBase, window


class StatusMixin(AppBase):
    """The cards above the list: progress while recipes are fetched, the summary after, and the first-day welcome."""

    # --- progress and summary ---------------------------------------------
    def _build_progress(self, parent: tk.Misc) -> None:
        px = self.px
        card = self.card(parent, 'Card.TFrame')
        self.progress_card = card
        top = ttk.Frame(card, style='Surface.TFrame')
        top.pack(fill='x')
        self.progress_icon = Spinner(top, window(self))
        self.progress_icon.pack(side='left', padx=(0, px(12)))
        texts = ttk.Frame(top, style='Surface.TFrame')
        texts.pack(side='left', fill='x', expand=True)
        self.progress_title = tk.StringVar()
        ttk.Label(texts, textvariable=self.progress_title, style='CardTitle.TLabel').pack(anchor='w')
        self.activity = tk.StringVar()
        ttk.Label(texts, textvariable=self.activity, style='CardSub.TLabel').pack(anchor='w')
        self.stopbtn = ttk.Button(
            top, text='Pausar', style='Card.TButton', compound='left', command=self.pause
        )
        self.stopbtn.pack(side='right')
        self.progress = ProgressBar(card, window(self))
        self.progress.pack(fill='x', pady=(px(14), 0))

    def _build_summary(self, parent: tk.Misc) -> None:
        px = self.px
        card = self.card(parent, 'Card.TFrame')
        self.summary_card = card
        self.summary_icon = ttk.Label(card, style='Card.TLabel')
        self.summary_icon.pack(side='left', padx=(0, px(14)))
        texts = ttk.Frame(card, style='Surface.TFrame')
        texts.pack(side='left', fill='x', expand=True)
        self.summary_title = tk.StringVar()
        self.summary_text = tk.StringVar()
        ttk.Label(texts, textvariable=self.summary_title, style='CardTitle.TLabel').pack(anchor='w')
        ttk.Label(texts, textvariable=self.summary_text, style='CardSub.TLabel', wraplength=px(560)).pack(
            anchor='w'
        )
        self.summary_saved = ttk.Label(texts, style='CardAccent.TLabel', compound='left')
        self.summary_close = ttk.Button(card, style='CardIcon.TButton', command=self.dismiss_summary)
        self.summary_close.pack(side='right', padx=(px(8), 0))
        self.summary_export_btn = ttk.Button(card, style='Card.TButton', command=self.export)
        self.summary_review_btn = ttk.Button(
            card, text='Revisar agora', style='CardPrimary.TButton', command=self.next_review
        )
        self.summary_retry_btn = ttk.Button(card, style='Card.TButton', command=self.retry_failed)
        self.summary_resend_btn = ttk.Button(card, style='CardPrimary.TButton', command=self.resend_all)
        # YouTube asked for a pause: the explanation is one click away, never a window that pops up.
        self.summary_explain_btn = ttk.Button(
            card, text='O que aconteceu?', style='Card.TButton', command=self.explain_blocked
        )

    # --- list + review panel ---------------------------------------------
    def _build_welcome(self, parent: tk.Misc) -> None:
        """Empty day: three calm steps instead of a blank screen."""
        px = self.px
        self.welcome = ttk.Frame(parent)
        steps = (
            ('paste', '1. Copie os links', 'No e-mail, selecione tudo e copie (Ctrl+C).'),
            ('sparkle', '2. Cole aqui', 'Ou deixe que eu aviso quando você copiar links de receitas.'),
            ('doc', '3. Confira e crie', 'Revise cada lista e receba os documentos prontos no Word.'),
        )
        self.welcome_icons: list[tuple[ttk.Label, str]] = []

        def rewrap(label: ttk.Label, width: int) -> None:
            # Re-wrapping changes the label's own width a little, which resizes the cell again:
            # ignore changes of a few pixels so the two can't chase each other forever.
            wrap = max(px(120), width - px(12))
            if abs(wrap - int(label.cget('wraplength') or 0)) > px(6):
                label.configure(wraplength=wrap)

        for col, (icon, title, text) in enumerate(steps):
            cell = ttk.Frame(self.welcome)
            cell.grid(row=0, column=col, sticky='nsew', padx=(0 if col == 0 else px(14), 0))
            self.welcome.columnconfigure(col, weight=1, uniform='step')
            mark = ttk.Label(cell)
            mark.pack(anchor='w')
            self.welcome_icons.append((mark, icon))
            ttk.Label(cell, text=title, style='Section.TLabel').pack(anchor='w', pady=(px(8), px(2)))
            note = ttk.Label(cell, text=text, style='Sub.TLabel', wraplength=px(300), justify='left')
            note.pack(anchor='w', fill='x')

            def follow(event: tk.Event, note: ttk.Label = note) -> None:
                rewrap(note, event.width)

            cell.bind('<Configure>', follow, add='+')
