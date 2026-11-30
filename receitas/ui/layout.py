"""Window layout: builds the widgets and adapts them to small screens and large fonts."""

import tkinter as tk
from tkinter import ttk

from receitas.storage.files import day_name
from receitas.system.desktop import open_path
from receitas.ui.theme import INK


class LayoutMixin:
    def build(self):
        main = ttk.Frame(self.root, padding=14)
        self.mainframe = main
        main.pack(fill='both', expand=True)
        h = ttk.Frame(main)
        self.header = h
        h.pack(fill='x')
        self.header_logo = ttk.Label(h, image=self.header_icon) if hasattr(self, 'header_icon') else None
        if self.header_logo:
            self.header_logo.pack(side='left', padx=(0, 8))
        self.header_title = ttk.Label(h, text='Receitas do dia', style='Title.TLabel')
        self.header_title.pack(side='left')
        self.settings_btn = ttk.Button(h, text='Configurações', command=self.settings_window)
        self.settings_btn.pack(side='right')
        self.helpbtn = ttk.Button(h, text='Como usar', command=self.help)
        self.helpbtn.pack(side='right', padx=6)
        self.dayvar = tk.StringVar(value=day_name(self.iso))
        self.historyvar = tk.StringVar(value='Histórico…')
        self.historybox = ttk.Combobox(h, textvariable=self.historyvar, state='readonly', width=13)
        self.historybox.bind('<<ComboboxSelected>>', self.pick_history)
        self.displaydate = tk.StringVar(value=self.dayvar.get() + ' ▾')
        self.dayvar.trace_add('write', lambda *_: self.displaydate.set(self.dayvar.get() + ' ▾'))
        self.daylabel = ttk.Button(h, textvariable=self.displaydate, command=self.calendar_window)
        self.daylabel.pack(side='right', padx=6)
        self.todaybtn = ttk.Button(h, text='Hoje', command=self.today)
        self.todaybtn.pack(side='right')
        self.mode_text = tk.StringVar()
        self.mode_label = ttk.Label(main, textvariable=self.mode_text, style='Sub.TLabel')
        self.mode_label.pack(anchor='w', pady=(2, 12))
        top = ttk.Frame(main)
        self.input_section = top
        top.pack(fill='x')
        self.input_heading = ttk.Label(top, text='1. Cole o e-mail ou os links', style='Section.TLabel')
        self.input_heading.pack(anchor='w')
        inputrow = ttk.Frame(top)
        inputrow.pack(fill='x', pady=(5, 9))
        self.input = tk.Text(
            inputrow,
            height=2,
            width=1,
            wrap='word',
            font=(self.font_family, 10),
            bg='white',
            fg=INK,
            relief='flat',
            padx=9,
            pady=7,
            undo=True,
        )
        ibar = ttk.Frame(inputrow)
        self.input_actions = ibar
        ibar.pack(side='right', fill='y', padx=(10, 0))
        self.runbtn = ttk.Button(
            ibar, text='Buscar ingredientes', style='Primary.TButton', command=self.process
        )
        self.runbtn.pack(fill='x')
        self.pastebtn = ttk.Button(ibar, text='Colar e-mail', command=self.paste)
        self.pastebtn.pack(fill='x', pady=(5, 0))
        self.input.pack(side='left', fill='both', expand=True)
        self.polish_text(self.input)
        footer = ttk.Frame(main)
        self.footer = footer
        footer.pack(side='bottom', fill='x', pady=(10, 0))
        self.activity = tk.StringVar()
        self.activity_label = ttk.Label(footer, textvariable=self.activity, style='Sub.TLabel')
        self.activity_label.pack(side='left', padx=(0, 8))
        self.status = tk.StringVar(value='Tudo pronto ♡')
        self.status_label = ttk.Label(footer, textvariable=self.status, style='Sub.TLabel', wraplength=440)
        self.status_label.pack(side='left', fill='x', expand=True)
        self.stopbtn = ttk.Button(footer, text='Pausar', command=self.pause, state='disabled')
        self.exportbtn = ttk.Button(
            footer, text='Gerar documentos', style='Primary.TButton', command=self.export
        )
        self.progress = ttk.Progressbar(main, mode='determinate')
        self.progress.pack(side='bottom', fill='x', pady=(8, 0))
        split = ttk.Panedwindow(main, orient='horizontal')
        self.main_split = split
        split.pack(fill='both', expand=True)
        left = ttk.Frame(split, width=300, padding=(0, 0, 8, 0))
        self.list_panel = left
        left.grid_propagate(False)
        right = ttk.Frame(split, padding=(8, 0, 0, 0))
        split.add(left, weight=0)
        split.add(right, weight=1)
        # Reserve the expanding row for the list, rather than stacking two full-width buttons.
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)
        lhead = ttk.Frame(left)
        lhead.grid(row=0, column=0, sticky='ew')
        ttk.Label(lhead, text='2. Receitas', style='Section.TLabel').pack(side='left')
        self.counts = tk.StringVar()
        self.count_label = ttk.Label(left, textvariable=self.counts, style='Sub.TLabel', wraplength=270)
        self.count_label.grid(row=1, column=0, sticky='ew', pady=(2, 4))
        treeframe = ttk.Frame(left)
        treeframe.grid(row=2, column=0, sticky='nsew')
        treeframe.rowconfigure(0, weight=1)
        treeframe.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            treeframe,
            columns=('name', 'status'),
            displaycolumns=(),
            show='tree',
            selectmode='browse',
            height=4,
        )
        self.tree.column('#0', width=250, minwidth=100, stretch=True)
        self.tree.column('name', width=1)
        self.tree.column('status', width=1)
        self.tree.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(treeframe, orient='vertical', command=self.tree.yview)
        sb.grid(row=0, column=1, sticky='ns')
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind('<<TreeviewSelect>>', self.select_row)
        self.tree.bind('<Double-1>', self.open_selected_document)
        actions = ttk.Frame(left)
        actions.grid(row=3, column=0, sticky='ew', pady=(5, 0))
        actions.columnconfigure((0, 1), weight=1)
        self.videobtn = ttk.Button(actions, text='Abrir vídeo', command=self.video, state='disabled')
        self.videobtn.grid(row=0, column=0, sticky='ew', padx=(0, 3))
        self.clearbtn = ttk.Button(actions, text='Limpar lista', command=self.clear_list)
        self.clearbtn.grid(row=0, column=1, sticky='ew', padx=(3, 0))
        for tag, color in [
            ('warning', '#fff0d8'),
            ('review', '#fff0d8'),
            ('error', '#fce1df'),
            ('save_error', '#fce1df'),
            ('upload_error', '#fce1df'),
            ('approved', '#e8f2e7'),
            ('uploaded', '#e8f2e7'),
            ('saved', '#e8f2e7'),
        ]:
            self.tree.tag_configure(tag, background=color)

        rh = ttk.Frame(right)
        self.review_header = rh
        rh.pack(fill='x')
        self.review_title = ttk.Label(rh, text='3. Conferir receita', style='Section.TLabel')
        self.review_title.pack(side='left')
        self.more = ttk.Menubutton(rh, text='Mais opções')
        self.more.pack(side='right')
        self.menu = tk.Menu(self.more, tearoff=False)
        self.more.configure(menu=self.menu)
        self.name = tk.StringVar()
        self.name.trace_add('write', self.mark_dirty)
        self.nameentry = ttk.Entry(right, textvariable=self.name)
        self.nameentry.pack(fill='x', pady=(6, 3))
        self.channel = tk.StringVar(value='Selecione uma receita.')
        self.channel_label = ttk.Label(right, textvariable=self.channel, style='Sub.TLabel')
        self.channel_label.pack(anchor='w')
        self.note = tk.StringVar()
        notebar = ttk.Frame(right)
        self.notebar = notebar
        notebar.pack(fill='x', pady=(4, 4))
        self.detailsbtn = ttk.Button(notebar, text='Detalhes', command=self.show_note, state='disabled')
        self.detailsbtn.pack(side='right', padx=(5, 0))
        note_label = ttk.Label(notebar, textvariable=self.note, style='Sub.TLabel', wraplength=420)
        self.note_label = note_label
        note_label.pack(side='left', fill='x', expand=True)
        notebar.bind(
            '<Configure>',
            lambda e: note_label.configure(
                wraplength=0
                if self.compact_layout
                else max(100, e.width - self.detailsbtn.winfo_reqwidth() - 12)
            ),
        )
        bar = ttk.Frame(right)
        bar.pack(side='bottom', fill='x', pady=(8, 0))
        self.reviewbtn = ttk.Button(
            bar, text='✓ Conferi e aprovo', style='Primary.TButton', command=self.approve
        )
        self.reviewbtn.pack(side='right')
        self.docbtn = ttk.Button(bar, text='Abrir documento', command=self.open_document)
        compare = ttk.Panedwindow(right, orient='horizontal')
        compare.pack(fill='both', expand=True)
        a = ttk.Frame(compare, padding=(0, 0, 5, 0))
        b = ttk.Frame(compare, padding=(5, 0, 0, 0))
        compare.add(a, weight=1)
        compare.add(b, weight=1)
        self.source_title = tk.StringVar(value='Descrição original')
        ttk.Label(a, textvariable=self.source_title, style='Section.TLabel').pack(anchor='w', pady=(0, 4))
        ttk.Label(b, text='Ingredientes editáveis', style='Section.TLabel').pack(anchor='w', pady=(0, 4))
        self.source = self.textbox(a)
        self.source.configure(state='disabled')
        self.ingredients = self.textbox(b)
        self.ingredients.bind('<<Modified>>', self.on_edit)
        split.bind('<Configure>', self.ensure_list_geometry, add='+')
        split.bind('<ButtonRelease-1>', self.ensure_list_geometry, add='+')
        self.root.after_idle(self.ensure_list_geometry)
        self.root.bind('<Configure>', self.adapt_layout, add='+')
        self.menu_actions = {}
        for key, label, cmd in [
            ('next', 'Próxima pendência', self.next_review),
            ('note', 'Ver detalhes da receita', self.show_note),
            ('original', 'Ver descrição original', self.show_original),
            ('remote', 'Marcar cópia do Drive conferida', self.confirm_remote),
            ('copy', 'Copiar ingredientes', self.copy_ingredients),
            ('save', 'Salvar alterações', self.save_review),
            ('preview', 'Prévia do documento', self.preview),
            ('retry', 'Refazer extração', self.retry),
            ('remove', 'Remover receita', self.remove),
            ('folder', 'Abrir pasta de documentos', self.open_folder),
            ('data', 'Abrir pasta de dados e logs', lambda: open_path(self.home)),
            ('historysave', 'Salvar histórico', self.save_history),
            ('sync', 'Enviar ao Drive', self.upload),
            ('add', 'Adicionar links sem processar', self.add),
            ('today', 'Voltar para hoje', self.today),
            ('date', 'Abrir outra data…', self.choose_date),
            ('restore', 'Restaurar última lista limpa', self.restore_list),
            ('help', 'Ajuda', self.help),
            ('about', 'Sobre o Esquematizador', self.about),
        ]:
            self.menu.add_command(label=label, command=cmd)
            self.menu_actions[key] = self.menu.index('end')
            if key in ('remove', 'add', 'restore'):
                self.menu.add_separator()
        self.lockables = [
            self.settings_btn,
            self.pastebtn,
            self.runbtn,
            self.clearbtn,
            self.reviewbtn,
            self.exportbtn,
            self.nameentry,
            self.historybox,
            self.daylabel,
            self.todaybtn,
            self.more,
        ]
        self.root.bind('<Control-Return>', lambda e: self.process() if not self.busy else None)
        self.root.bind('<Control-s>', lambda e: self.save_review() if not self.busy and self.get() else None)
        self.root.bind('<F1>', lambda e: self.help())

    def ensure_list_geometry(self, event=None):
        split = self.main_split
        if split.winfo_width() < 500 or not split.winfo_ismapped():
            return
        target = self.list_width()
        current = split.sashpos(0)
        # The pane can start at zero while Tk negotiates its initial geometry.
        if current < target or current > split.winfo_width() - 240:
            split.sashpos(0, target)

    def list_width(self):
        # Accommodate accessibility fonts and DPI without allowing the list to collapse.
        desired = max(250, self.bodyfont.measure('Abrir vídeo   Limpar lista') + 68)
        return min(max(230, self.main_split.winfo_width() // 2), desired)

    def adapt_layout(self, event):
        if event.widget is not self.root:
            return
        font_px = self.bodyfont.metrics('linespace')
        compact = event.height < 700 or event.height < font_px * 31 or event.width < 960
        narrow = (
            event.width
            < self.header_title.winfo_reqwidth()
            + sum(w.winfo_reqwidth() for w in (self.settings_btn, self.helpbtn, self.daylabel, self.todaybtn))
            + 100
        )
        state = (compact, narrow, font_px)
        if state == getattr(self, 'layout_state', None):
            return
        self.layout_state = state
        self.compact_layout = compact
        self.mainframe.configure(padding=8 if compact else 14)
        self.input.configure(height=1 if compact else 2)
        self.runbtn.pack_forget()
        self.pastebtn.pack_forget()
        if compact:
            self.mode_label.pack_forget()
            self.channel_label.pack_forget()
            self.review_title.pack_forget()
            self.nameentry.pack_forget()
            self.nameentry.pack(in_=self.review_header, side='left', fill='x', expand=True, padx=(0, 4))
            self.input_heading.configure(text='1. E-mail ou links')
            self.footer.pack_configure(pady=(3, 0))
            self.progress.pack_configure(pady=(3, 0))
            self.notebar.pack_configure(pady=(2, 2))
            self.note_label.configure(wraplength=0)
            self.status_label.configure(wraplength=0)
            self.runbtn.pack(side='right', fill='y')
            self.pastebtn.pack(side='left', fill='y', padx=(0, 6))
        else:
            self.review_title.pack(side='left', before=self.more)
            self.nameentry.pack_forget()
            self.nameentry.pack(
                before=self.channel_label if self.channel_label.winfo_manager() else self.notebar,
                fill='x',
                pady=(6, 3),
            )
            self.mode_label.pack(before=self.input_section, anchor='w', pady=(2, 12))
            self.channel_label.pack(before=self.notebar, anchor='w')
            self.input_heading.configure(text='1. Cole o e-mail ou os links')
            self.footer.pack_configure(pady=(10, 0))
            self.progress.pack_configure(pady=(8, 0))
            self.notebar.pack_configure(pady=(4, 4))
            self.note_label.configure(
                wraplength=max(100, self.notebar.winfo_width() - self.detailsbtn.winfo_reqwidth() - 12)
            )
            self.status_label.configure(wraplength=440)
            self.runbtn.pack(fill='x')
            self.pastebtn.pack(fill='x', pady=(5, 0))
        if narrow:
            self.header_title.pack_forget()
            if self.header_logo:
                self.header_logo.pack_forget()
            self.videobtn.configure(text='Vídeo')
            self.clearbtn.configure(text='Limpar')
            self.settings_btn.configure(text='Ajustes')
            self.helpbtn.configure(text='Ajuda')
            self.pastebtn.configure(text='Colar')
        else:
            if self.header_logo:
                self.header_logo.pack(before=self.settings_btn, side='left', padx=(0, 8))
            self.header_title.pack(before=self.settings_btn, side='left')
            self.videobtn.configure(text='Abrir vídeo')
            self.clearbtn.configure(text='Limpar lista')
            self.settings_btn.configure(text='Configurações')
            self.helpbtn.configure(text='Como usar')
            self.pastebtn.configure(text='Colar e-mail')
        self.count_label.configure(wraplength=0 if compact else 270)
        self.update_counts()
        self.root.after_idle(self.ensure_list_geometry)
