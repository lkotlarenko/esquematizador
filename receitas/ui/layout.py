"""The "Hoje" screen: paste card → one main button → progress, then cards and review.

Only what is needed right now is visible: the review panel appears when a recipe
is selected, the progress card while recipes are being fetched, and a summary
card when a batch finishes. Rare actions live in the "⋯" menu.
"""

import tkinter as tk
from datetime import date, datetime
from tkinter import ttk

from receitas.domain import seasons
from receitas.ui.cards import RecipeList
from receitas.ui.charts import ProgressBar, Spinner
from receitas.ui.seasonal import SeasonBand
from receitas.ui.theme import bind_shortcut

WEEKDAYS = ('segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo')
MONTHS_LOWER = (
    'janeiro',
    'fevereiro',
    'março',
    'abril',
    'maio',
    'junho',
    'julho',
    'agosto',
    'setembro',
    'outubro',
    'novembro',
    'dezembro',
)


def friendly_date(iso):
    """A date as the header shows it: "terça, 1 de dezembro"."""
    d = date.fromisoformat(iso)
    return f'{WEEKDAYS[d.weekday()]}, {d.day} de {MONTHS_LOWER[d.month - 1]}'


MENU_ITEMS = [
    ('next', 'Ir para a próxima que precisa de você'),
    ('note', 'Entender esta receita'),
    ('original', 'Ver a descrição completa do vídeo'),
    ('copy', 'Copiar os ingredientes'),
    ('save', 'Salvar alterações da receita'),
    ('preview', 'Ver prévia do documento'),
    ('single', 'Criar só o documento desta receita'),
    ('retry', 'Buscar esta receita de novo'),
    ('retryfailed', 'Tentar de novo as que deram erro'),
    ('remote', 'Já atualizei a cópia no Google Drive'),
    ('remove', 'Tirar esta receita da lista'),
    None,
    ('folder', 'Abrir pasta das receitas'),
    ('sync', 'Enviar documentos ao Google Drive'),
    ('add', 'Adicionar links sem buscar'),
    ('restore', 'Trazer de volta a lista apagada'),
    None,
    ('search', 'Procurar receitas…  (Ctrl+F)'),
    ('stats', 'Estatísticas'),
    ('today', 'Voltar para hoje'),
    ('date', 'Escolher outro dia…'),
    ('historysave', 'Salvar o histórico agora'),
    ('data', 'Abrir a pasta de dados (para pedir ajuda)'),
    None,
    ('updates', 'Procurar atualizações'),
    ('help', 'Como usar'),
    ('about', 'Sobre o Esquematizador'),
]


class LayoutMixin:
    """The main screen: header, paste card, progress and summary cards, list and review panel."""

    def build(self):
        px = self.px
        # The special weeks' decorative band (hidden on ordinary days); it sits above everything.
        self.season_band = SeasonBand(self.root, self)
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
        self.build_clipboard_card(self.body)
        self._build_welcome(self.body)
        self._build_progress(self.body)
        self._build_summary(self.body)
        self._build_content(self.body)
        self.toaster_ready()
        self.menu_actions = {}
        for item in MENU_ITEMS:
            if item is None:
                self.menu.add_separator()
                continue
            key, label = item
            self.menu.add_command(label=label, command=self.menu_command(key))
            self.menu_actions[key] = self.menu.index('end')
        # Rarely used things live one level down, so the menu stays short.
        self.extra_menu = tk.Menu(self.menu, tearoff=False)
        self.extra_menu.add_command(label='Salvar esta receita em PDF', command=lambda: self.save_pdf())
        self.extra_actions = {'pdf': self.extra_menu.index('end')}
        self.menu.add_separator()
        self.menu.add_cascade(label='Mais opções', menu=self.extra_menu)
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

    def menu_command(self, key):
        commands = {
            'next': self.next_review,
            'note': self.show_note,
            'original': self.show_original,
            'copy': self.copy_ingredients,
            'save': self.save_review,
            'preview': self.preview,
            'retry': self.retry,
            'single': self.export_one,
            'retryfailed': self.retry_failed,
            'remote': self.confirm_remote,
            'remove': self.remove,
            'folder': self.open_recipes_folder,
            'sync': self.upload,
            'add': self.add,
            'restore': self.restore_list,
            'today': self.today,
            'search': self.search_window,
            'stats': self.stats_window,
            'date': self.choose_date,
            'historysave': self.save_history,
            'data': self.open_data_folder,
            'updates': self.check_updates_now,
            'help': self.help,
            'about': self.about,
        }
        return commands[key]

    # --- header --------------------------------------------------------
    def _build_header(self, main):
        px = self.px
        h = ttk.Frame(main)
        self.header = h
        h.pack(fill='x', pady=(0, px(16)))
        self.header_logo = ttk.Label(h, image=self.header_icon) if hasattr(self, 'header_icon') else None
        if self.header_logo:
            self.header_logo.pack(side='left', padx=(0, px(12)))
        titles = ttk.Frame(h)
        titles.pack(side='left')
        self.header_title = ttk.Label(titles, text='Receitas de hoje', style='Title.TLabel')
        self.header_title.pack(anchor='w')
        dates = ttk.Frame(titles)
        dates.pack(anchor='w')
        self.dayvar = tk.StringVar(value=friendly_date(self.iso))
        self.daylabel = ttk.Button(
            dates,
            textvariable=self.dayvar,
            style='Ghost.TButton',
            compound='left',
            command=self.calendar_window,
        )
        self.daylabel.pack(side='left')
        self.todaybtn = ttk.Button(dates, text='Voltar para hoje', style='Link.TButton', command=self.today)
        self.more = ttk.Menubutton(h, style='TMenubutton', direction='below')
        self.more.pack(side='right')
        self.menu = tk.Menu(self.more, tearoff=False)
        self.more.configure(menu=self.menu)
        self.settings_btn = ttk.Button(
            h, text='Configurações', style='Ghost.TButton', compound='left', command=self.settings_window
        )
        self.settings_btn.pack(side='right', padx=(px(4), 0))
        self.helpbtn = ttk.Button(
            h, text='Como usar', style='Ghost.TButton', compound='left', command=self.help
        )
        self.helpbtn.pack(side='right')

    # --- paste card ------------------------------------------------------
    def _build_compose(self, parent):
        card = self.card(parent, 'Hero.TFrame')
        self.compose = card
        card.pack(fill='x')
        self.compose_title = ttk.Label(card, style='CardTitle.TLabel')
        self.compose_hint = ttk.Label(
            card,
            text='Pode colar o e-mail inteiro: eu encontro os vídeos e ignoro os links repetidos.',
            style='CardSub.TLabel',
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
        self.compose_mode = None
        self.arrange_compose(compact=False)

    # The big paste box shrinks on short screens so the three welcome steps stay visible. The two
    # limits are far apart on purpose: changing the box's height changes the window's wanted
    # height, and with one single limit the two could chase each other forever.
    SHORT_BELOW = 720
    ROOMY_FROM = 840

    def roomy_input_lines(self, height=None):
        height = self.root.winfo_height() if height is None else height
        current = int(self.input.cget('height')) if hasattr(self, 'input') else 6
        if height <= 1:
            return current
        if height < self.px(self.SHORT_BELOW):
            return 3
        if height >= self.px(self.ROOMY_FROM):
            return 6
        return current  # in between: keep whatever it is now

    def fit_compose(self, event):
        if event.widget is self.root and self.compose_mode is False:
            lines = self.roomy_input_lines(event.height)
            if int(self.input.cget('height')) != lines:
                self.input.configure(height=lines)

    def arrange_compose(self, compact):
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
            self.mode_label.pack(side='left')
            self.runbtn.pack(side='right')
            self.pastebtn.pack(side='right', padx=(0, px(10)))
        self.root.after_idle(self.update_placeholder)

    def update_placeholder(self):
        try:
            empty = not self.input.get('1.0', 'end-1c').strip()
        except tk.TclError:
            return
        if empty and self.root.focus_get() is not self.input:
            self.placeholder.place(x=self.px(12), y=self.px(8))
        else:
            self.placeholder.place_forget()

    # --- progress and summary ---------------------------------------------
    def _build_progress(self, parent):
        px = self.px
        card = self.card(parent, 'Card.TFrame')
        self.progress_card = card
        top = ttk.Frame(card, style='Surface.TFrame')
        top.pack(fill='x')
        self.progress_icon = Spinner(top, self)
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
        self.progress = ProgressBar(card, self)
        self.progress.pack(fill='x', pady=(px(14), 0))

    def _build_summary(self, parent):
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

    # --- list + review panel ---------------------------------------------
    def _build_welcome(self, parent):
        """Empty day: three calm steps instead of a blank screen."""
        px = self.px
        self.welcome = ttk.Frame(parent)
        steps = (
            ('paste', '1. Copie os links', 'No e-mail, selecione tudo e copie (Ctrl+C).'),
            ('sparkle', '2. Cole aqui', 'Ou deixe que eu aviso quando você copiar links de receitas.'),
            ('doc', '3. Confira e crie', 'Revise cada lista e receba os documentos prontos no Word.'),
        )
        self.welcome_icons = []

        def rewrap(label, width):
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
            cell.bind('<Configure>', lambda e, n=note: rewrap(n, e.width), add='+')

    def _build_content(self, parent):
        px = self.px
        content = ttk.Frame(parent)
        self.content = content
        content.columnconfigure(0, weight=0, minsize=px(360))
        content.columnconfigure(1, weight=1)
        content.rowconfigure(0, weight=1)
        left = ttk.Frame(content)
        self.list_panel = left
        left.grid(row=0, column=0, sticky='nsew')
        head = ttk.Frame(left)
        head.pack(fill='x', pady=(0, px(8)))
        self.list_title = ttk.Label(head, text='Receitas', style='Section.TLabel')
        self.list_title.pack(side='left')
        self.counts = tk.StringVar()
        self.count_label = ttk.Label(head, textvariable=self.counts, style='Sub.TLabel')
        self.count_label.pack(side='left', padx=(px(10), 0))
        self.clearbtn = ttk.Button(
            head, text='Limpar lista', style='Ghost.TButton', compound='left', command=self.clear_list
        )
        self.clearbtn.pack(side='right')
        self.recipes = RecipeList(left, self, self.select_row, self.open_selected_document)
        self.recipes.pack(fill='both', expand=True)

        panel = self.card(content, 'Card.TFrame')
        self.review_panel = panel
        # Packed first so the main action stays visible even when the window is short.
        bar = ttk.Frame(panel, style='Surface.TFrame')
        bar.pack(side='bottom', fill='x', pady=(px(14), 0))
        self.reviewbtn = ttk.Button(
            bar, text='Conferi e aprovo', style='CardPrimary.TButton', compound='left', command=self.approve
        )
        self.reviewbtn.pack(side='right')
        self.docbtn = ttk.Button(
            bar,
            text='Abrir documento',
            style='CardGhost.TButton',
            compound='left',
            command=self.open_document,
        )
        top = ttk.Frame(panel, style='Surface.TFrame')
        top.pack(fill='x')
        self.backbtn = ttk.Button(
            top, text='Lista', style='CardGhost.TButton', compound='left', command=self.back_to_list
        )
        self.closepanel = ttk.Button(top, style='CardIcon.TButton', command=self.back_to_list)
        self.closepanel.pack(side='right')
        self.name = tk.StringVar()
        self.name.trace_add('write', self.mark_dirty)
        self.nameentry = ttk.Entry(top, textvariable=self.name, style='Card.TEntry', font=self.headingfont)
        self.nameentry.pack(side='left', fill='x', expand=True, padx=(0, px(8)))
        meta = ttk.Frame(panel, style='Surface.TFrame')
        meta.pack(fill='x', pady=(px(6), 0))
        self.channel = tk.StringVar()
        ttk.Label(meta, textvariable=self.channel, style='CardSub.TLabel').pack(side='left')
        self.videobtn = ttk.Button(
            meta, text='Abrir vídeo', style='CardGhost.TButton', compound='left', command=self.video
        )
        self.videobtn.pack(side='right')
        self.notebox = self.card(panel, 'Look.TFrame')
        self.notebox.pack(fill='x', pady=(px(10), px(12)))
        self.note_icon = ttk.Label(self.notebox, style='Look.TLabel')
        self.note_icon.pack(side='left', anchor='n', padx=(0, px(10)))
        self.note = tk.StringVar()
        self.note_label = ttk.Label(self.notebox, textvariable=self.note, style='Look.TLabel', justify='left')
        self.note_label.pack(side='left', fill='x', expand=True)
        self.notebox.bind(
            '<Configure>', lambda e: self.note_label.configure(wraplength=max(160, e.width - px(190)))
        )
        self.detailsbtn = ttk.Button(
            self.notebox, text='Entender o problema', style='Look.TButton', command=self.show_note
        )
        compare = ttk.Frame(panel, style='Surface.TFrame')
        compare.pack(fill='both', expand=True)
        compare.columnconfigure((0, 1), weight=1, uniform='compare')
        compare.rowconfigure(1, weight=1)
        self.source_title = tk.StringVar(value='Descrição do vídeo')
        ttk.Label(compare, textvariable=self.source_title, style='CardSmall.TLabel').grid(
            row=0, column=0, sticky='w', pady=(0, px(4))
        )
        ttk.Label(compare, text='Ingredientes (pode corrigir)', style='CardSmall.TLabel').grid(
            row=0, column=1, sticky='w', padx=(px(12), 0), pady=(0, px(4))
        )
        left_box = ttk.Frame(compare, style='Surface.TFrame')
        left_box.grid(row=1, column=0, sticky='nsew')
        right_box = ttk.Frame(compare, style='Surface.TFrame')
        right_box.grid(row=1, column=1, sticky='nsew', padx=(px(12), 0))
        self.source = self.textbox(left_box, readonly=True)
        self.source.configure(state='disabled')
        self.ingredients = self.textbox(right_box)
        self.ingredients.bind('<<Modified>>', self.on_edit)

    # --- icons follow the theme ----------------------------------------------
    def apply_icons(self):
        c = self.colors
        ink, muted = c['ink'], c['muted']
        self.daylabel.configure(image=self.icon('calendar', 16, muted))
        self.settings_btn.configure(image=self.icon('gear', 18, ink))
        self.helpbtn.configure(image=self.icon('help', 18, ink))
        self.more.configure(image=self.icon('more', 20, ink))
        self.runbtn.configure(image=self.icon('sparkle', 18, c['accent_ink']))
        self.pastebtn.configure(image=self.icon('paste', 18, ink))
        self.stopbtn.configure(image=self.icon('pause', 16, ink))
        self.clearbtn.configure(image=self.icon('trash', 16, muted))
        self.closepanel.configure(image=self.icon('close', 16, muted))
        self.summary_close.configure(image=self.icon('close', 16, muted))
        self.backbtn.configure(image=self.icon('back', 16, ink))
        self.videobtn.configure(image=self.icon('play', 18, ink))
        self.docbtn.configure(image=self.icon('doc', 18, ink))
        self.reviewbtn.configure(image=self.icon('check', 18, c['accent_ink']))
        self.exportbtn.configure(image=self.icon('doc', 18, c['accent_ink']))
        self.folderbtn.configure(image=self.icon('folder', 18, c['accent']))
        self.ttk_style.configure(
            'Placeholder.TLabel', background=c['field'], foreground=muted, font=self.bodyfont
        )
        self.recipes.recolor()
        self.menu.configure(
            background=c['surface'],
            foreground=ink,
            activebackground=c['select'],
            activeforeground=ink,
            disabledforeground=c['disabled_ink'],
        )

    def on_theme_changed(self):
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

    def show_season(self):
        """Show the special week's band (or hide it), following the real date."""
        band = getattr(self, 'season_band', None)
        if band is None:
            return
        season = getattr(self, 'active_season', None)
        if season:
            if not band.winfo_manager():
                band.pack(side='top', fill='x', before=self.mainframe)
        elif band.winfo_manager():
            band.pack_forget()
        band.set_season(season)

    def watch_season(self):
        """The app may stay open across midnight into (or out of) a special week."""
        if getattr(self, 'closed', False):
            return
        if seasons.season() != getattr(self, 'season_day_key', None):
            self.season_day_key = seasons.season()
            self.style()
        self.root.after(15 * 60 * 1000, self.watch_season)

    # --- what is visible right now -------------------------------------------
    def update_view(self):
        px = self.px
        has_rows = bool(self.rows)
        now = datetime.now()
        if self.iso == date.today().isoformat():
            self.header_title.configure(text='Receitas de hoje')
            self.todaybtn.pack_forget()
        else:
            self.header_title.configure(text='Receitas do dia')
            if not self.todaybtn.winfo_manager():
                self.todaybtn.pack(side='left', padx=(px(4), 0))
        self.dayvar.set(friendly_date(self.iso))
        # Greeting from the real date and clock, never from the day being viewed.
        hello = seasons.greeting(seasons.display_name(self.settings), now, seasons.season())
        self.compose_title.configure(text=f'{hello} Cole aqui o e-mail com os links das receitas ♡')
        self.arrange_compose(compact=has_rows)
        # The paste card steps aside while a batch runs (the progress card takes its place) and,
        # on small windows, while a recipe is being reviewed.
        reviewing_small = bool(self.compact_layout) and has_rows and self.current is not None
        self._show(self.compose, not reviewing_small and not self.busy)
        self.placeholder.configure(
            text='Tem mais links? Cole aqui (Ctrl+V)…'
            if has_rows
            else 'Clique aqui e aperte Ctrl+V para colar…'
        )
        # Cards always stack above the recipe area, which takes whatever space is left.
        self._show(self.content, has_rows, fill='both', expand=True, pady=(px(18), 0))
        welcome = not has_rows and not self.busy and not getattr(self, 'clip_offer', None)
        if welcome:
            for mark, icon in self.welcome_icons:
                mark.configure(image=self.icon(icon, 26, self.colors['accent']))
        self._show(self.welcome, welcome, pady=(px(36), 0), padx=px(26))
        below = self.content if self.content.winfo_manager() else None
        self._show(
            self.clip_card,
            bool(getattr(self, 'clip_offer', None)) and not self.busy,
            pady=(px(14), 0),
            before=self.progress_card
            if self.progress_card.winfo_manager()
            else self.summary_card
            if self.summary_card.winfo_manager()
            else below,
        )
        self._show(self.progress_card, self.busy, pady=(px(14), 0), before=below)
        if self._show(
            self.summary_card,
            bool(getattr(self, 'summary', None)) and not self.busy,
            pady=(px(14), 0),
            before=below,
        ):
            self.slide_open(self.summary_card)
        compact = bool(self.compact_layout)
        panel = has_rows and self.current is not None
        if compact:
            if panel:
                self.list_panel.grid_remove()
                self.review_panel.grid(row=0, column=0, columnspan=2, sticky='nsew')
                if not self.backbtn.winfo_manager():
                    self.backbtn.pack(side='left', before=self.nameentry, padx=(0, px(6)))
                self.closepanel.pack_forget()
            else:
                self.review_panel.grid_remove()
                self.list_panel.grid(row=0, column=0, columnspan=2, sticky='nsew')
        else:
            self.backbtn.pack_forget()
            if not self.closepanel.winfo_manager():
                self.closepanel.pack(side='right')
            self.list_panel.grid(row=0, column=0, columnspan=1 if panel else 2, sticky='nsew')
            if panel:
                self.review_panel.grid(row=0, column=1, sticky='nsew', padx=(px(18), 0))
            else:
                self.review_panel.grid_remove()
        self.update_placeholder()

    def _show(self, widget, visible, **pack):
        if pack.get('before') is None:
            pack.pop('before', None)
        if visible and not widget.winfo_manager():
            if widget is self.compose and 'before' not in pack:
                children = [w for w in self.body.pack_slaves() if w is not widget]
                if children:
                    pack['before'] = children[0]
            widget.pack(fill=pack.pop('fill', 'x'), **pack)
            return True
        if not visible and widget.winfo_manager():
            widget.pack_forget()
        return False

    def slide_open(self, frame):
        """A card that just appeared opens with a short height tween (instant with "Menos animação")."""
        frame.pack_propagate(True)
        if self.motion.reduced():
            return
        frame.update_idletasks()
        full = frame.winfo_reqheight()
        if full <= 2:
            return
        frame.pack_propagate(False)
        frame.configure(height=1)
        self.motion.tween(
            1,
            full,
            180,
            lambda v: frame.configure(height=max(1, int(v))),
            lambda: frame.pack_propagate(True),
            key=('open', str(frame)),
        )

    def back_to_list(self):
        if not self.check_edits():
            return
        self.recipes.selection_clear()
        self.load_editor(None)
        self.update_view()

    def adapt_layout(self, event):
        if event.widget is not self.root:
            return
        # The header keeps its words until the window is really narrow; then icons, tightly spaced.
        narrow = event.width < self.px(880)
        if narrow != getattr(self, 'header_narrow', None):
            self.header_narrow = narrow
            for button, label in ((self.helpbtn, 'Como usar'), (self.settings_btn, 'Configurações')):
                button.configure(text='' if narrow else label, width=0 if narrow else '')
        short = event.height < self.px(520)
        if short != getattr(self, 'short_window', None):
            self.short_window = short
            self.update_controls()
        compact = event.width < self.px(1040)
        if compact == self.compact_layout:
            return
        self.compact_layout = compact
        self.update_view()
