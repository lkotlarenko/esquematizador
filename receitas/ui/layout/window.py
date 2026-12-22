"""The "Hoje" screen: paste card → one main button → progress, then cards and review.

Only what is needed right now is visible: the review panel appears when a recipe
is selected, the progress card while recipes are being fetched, and a summary
card when a batch finishes. Rare actions live in the "⋯" menu.

Each area is built in its own module: ``header``, ``compose`` (the paste card), ``status``
(progress, summary, welcome) and ``content`` (list and review panel).
"""

import tkinter as tk
from tkinter import ttk

from receitas.ui.helptip import recolor_tips
from receitas.ui.layout.compose import ComposeMixin
from receitas.ui.layout.content import ContentMixin
from receitas.ui.layout.header import MENU_COLUMNS, MENU_GROUPS, HeaderMixin
from receitas.ui.layout.status import StatusMixin
from receitas.ui.seasonal import SeasonBand
from receitas.ui.state import window
from receitas.ui.theme import bind_shortcut


class LayoutMixin(HeaderMixin, ComposeMixin, StatusMixin, ContentMixin):
    """The main screen: header, paste card, progress and summary cards, list and review panel."""

    def build(self) -> None:
        px = self.px
        # The special weeks' decorative band (hidden on ordinary days); it sits above everything.
        self.season_band = SeasonBand(self.root, window(self))
        main = ttk.Frame(self.root, padding=(px(28), px(20), px(28), px(16)))
        self.mainframe = main
        main.pack(fill='both', expand=True)
        self._build_header(main)
        footer = ttk.Frame(main)
        self.footer = footer
        footer.pack(side='bottom', fill='x', pady=(px(12), 0))
        self.status = tk.StringVar(value='')
        self.status_label = ttk.Label(footer, textvariable=self.status, style='Sub.TLabel')
        self.status_label.pack(side='left', fill='x', expand=True)
        self.exportbtn = ttk.Button(
            footer, text='Criar documentos', style='Primary.TButton', compound='left', command=self.export
        )
        self.folderbtn = ttk.Button(
            footer,
            text='Abrir pasta das receitas',
            style='Link.TButton',  # slim: the footer keeps its height on small screens
            compound='left',
            command=self.open_recipes_folder,
        )
        self.body = ttk.Frame(main)
        self.body.pack(fill='both', expand=True)
        self._build_compose(self.body)
        self.root.bind('<Configure>', self.fit_compose, add='+')
        self.root.bind('<Configure>', self.fit_band, add='+')
        self.build_clipboard_card(self.body)
        self._build_welcome(self.body)
        self._build_progress(self.body)
        self._build_summary(self.body)
        self._build_content(self.body)
        self.toaster_ready()
        self.menu_actions: dict[str, int] = {}
        self.extra_actions: dict[str, int] = {}
        groups = dict(MENU_GROUPS)
        for column, names in enumerate(MENU_COLUMNS):
            if column:
                self.menu.add_separator()
            for name in names:
                self.menu.add_heading(name)
                for key, label in groups[name]:
                    if key in ('pdf', 'print'):
                        command = self.save_pdf if key == 'pdf' else self.print_document
                        self.menu.add_command(label=label, command=command)
                        self.extra_actions[key] = self.menu.index('end')
                    else:
                        self.menu.add_command(label=label, command=self.menu_command(key))
                        self.menu_actions[key] = self.menu.index('end')
        self.extra_menu = self.menu  # PDF and printing now sit with the other recipe actions
        self.lockables = [
            self.settings_btn,
            self.pastebtn,
            self.runbtn,
            self.clearbtn,
            self.reviewbtn,
            self.exportbtn,
            self.nameentry,
            self.daylabel,
            self.todaybtn,
            self.more,
        ]
        bind_shortcut(self.root, 'Return', lambda e: self.process() if not self.busy else None)
        bind_shortcut(self.root, 's', lambda e: self.save_review() if not self.busy and self.get() else None)
        self.root.bind('<F1>', lambda e: self.help())
        bind_shortcut(self.root, 'f', lambda e: self.search_window() if not self.busy else None)
        for key in ('plus', 'equal', 'KP_Add'):
            bind_shortcut(self.root, key, lambda e: self.change_text_size(1))
        for key in ('minus', 'KP_Subtract'):
            bind_shortcut(self.root, key, lambda e: self.change_text_size(-1))
        self.root.bind('<Configure>', self.adapt_layout, add='+')
        self.apply_icons()

    # --- icons follow the theme ----------------------------------------------
    def apply_icons(self) -> None:
        c = self.colors
        ink, muted = c['ink'], c['muted']
        self.daylabel.configure(image=self.button_icon('calendar', 16, muted))
        self.settings_btn.configure(image=self.button_icon('gear', 18, ink))
        self.helpbtn.configure(image=self.button_icon('help', 18, ink))
        self.more.configure(image=self.button_icon('more', 20, ink))
        self.root.after_idle(self.fit_header)  # the words may fit (or not) with the new text size
        self.runbtn.configure(image=self.button_icon('sparkle', 18, c['accent_ink']))
        self.pastebtn.configure(image=self.button_icon('paste', 18, ink))
        self.stopbtn.configure(image=self.button_icon('pause', 16, ink))
        self.clearbtn.configure(image=self.button_icon('trash', 16, muted))
        self.closepanel.configure(image=self.button_icon('close', 16, muted))
        self.summary_close.configure(image=self.button_icon('close', 16, muted))
        self.backbtn.configure(image=self.button_icon('chevron_left', 16, ink))
        self.videobtn.configure(image=self.button_icon('play', 18, ink))
        self.docbtn.configure(image=self.button_icon('doc', 18, ink))
        self.printbtn.configure(image=self.button_icon('printer', 18, ink))
        self.reviewbtn.configure(image=self.button_icon('check', 18, c['accent_ink']))
        self.exportbtn.configure(image=self.button_icon('doc', 18, c['accent_ink']))
        self.folderbtn.configure(image=self.button_icon('folder', 18, c['accent']))
        self.ttk_style.configure(
            'Placeholder.TLabel', background=c['field'], foreground=muted, font=self.bodyfont
        )
        self.recipes.recolor()
        recolor_tips(window(self))
        self.menu.configure(
            background=c['surface'],
            foreground=ink,
            activebackground=c['select'],
            activeforeground=ink,
            disabledforeground=c['disabled_ink'],
        )

    def on_theme_changed(self) -> None:
        if hasattr(self, 'recipes'):
            self.apply_icons()
            self.refresh()
            self.update_view()
            if self.current:
                self.update_notebox(self.get())
        if getattr(self, 'stats_dialog', None):
            self.stats_render(animate=False)
        editor = getattr(self, 'template_window', None)
        if editor is not None:
            editor.restyle()
        self.show_season()
        if hasattr(self, 'progress'):
            self.progress.restyle()
            self.progress_icon.restyle()
