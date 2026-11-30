"""Portuguese desktop workflow; network I/O runs outside the Tk event loop."""

import os, sys, queue, threading, subprocess, webbrowser, copy, base64, pkgutil
from datetime import date, datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, font as tkfont
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from .core import (
    TEMPLATE,
    PROMPT,
    parse_email,
    atomic_json,
    save_document,
    day_name,
    render_template,
    needs_warning,
    eligible_for_export,
)
from . import __version__
from .models import MODELS, EFFORTS
from .recovery import (
    atomic_text,
    load_recoverable,
    clean_rows,
    clean_draft,
    clean_cleared,
    diagnostic,
    InstanceLock,
    AlreadyRunning,
)
from .ui import Extras
from .setup import effective_keys, save_configuration, SetupError
from .config import ConfigStore, app_home
from .document_format import recipe_title, FORMAT_DEFAULTS, FORMATTING_KEYS
from .editorial import warning_summary, snapshot, update_ingredient_section
from .transcript import fallback
from .services import youtube, extract, sync_local, connect_drive, upload_drive, ServiceError

APP_HOME = app_home()
BG = '#fff8f4'
INK = '#392b38'
MUTED = '#756471'
ACCENT = '#9b4770'
PALE = '#f5e2ea'
LABELS = {
    'pending': 'Aguardando',
    'processing': 'Processando…',
    'grounded': 'Lista localizada',
    'review': 'Revisão necessária',
    'error': 'Erro — tentar novamente',
    'approved': 'Aprovada',
    'saved': 'Documento criado',
    'uploaded': 'Enviada / copiada',
    'save_error': 'Erro ao gerar',
    'upload_error': 'Erro no envio',
}


def open_path(path):
    if sys.platform == 'win32':
        os.startfile(str(path))
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', str(path)])
    else:
        subprocess.Popen(['xdg-open', str(path)])


class App(Extras):
    def __init__(self, root, home=None):
        self.root = root
        self.home = Path(home or APP_HOME)
        self.home.mkdir(parents=True, exist_ok=True)
        self.token = self.home / 'drive-token.json'
        self.store = ConfigStore(self.home)
        self.history_unsaved = False
        self.recovery_notices = []
        # All user settings and keys live in one UI-managed file; no .env editing.
        self.settings, self.local_keys, self.migrated = self.store.load(self.recovery_notices)
        self.keys = effective_keys(self.local_keys)
        self.iso = date.today().isoformat()
        self.rows = []
        self.busy = False
        self.stop = threading.Event()
        self.events = queue.Queue()
        self.current = None
        self.editor_dirty = False
        self.loading_editor = False
        self.auto_after_export = False
        self.auto_after_process = False
        self.stage = ''
        self.progress_failed = False
        self.animation_phase = 0
        self.text_widgets = []
        self.compact_layout = None
        self.completed_count = 0
        root.title('Esquematizador de Receitas • ' + __version__)
        root.geometry(
            f'{min(1160, root.winfo_screenwidth() - 60)}x{min(790, root.winfo_screenheight() - 55)}'
        )
        root.minsize(850, 580)
        root.configure(bg=BG)
        self.install_icon()
        self.style()
        self.build()
        self.style()
        self.load_day()
        self.update_mode()
        self.adjust_access_size()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll_id = root.after(80, self.poll)
        self.anim_id = root.after(60, self.animate)
        self.draft_id = None
        self.restore_draft()
        self.input.bind('<<Modified>>', self.draft_changed, add='+')
        self.input.edit_modified(False)
        self.show_recovery()

    def install_icon(self):
        # The image is embedded inside the zipapp, independent of the working directory.
        try:
            data = pkgutil.get_data('receitas', 'icon.png')
            if data:
                self.app_icon = tk.PhotoImage(data=base64.b64encode(data).decode('ascii'))
                self.root.iconphoto(True, self.app_icon)
                if sys.platform == 'win32':
                    ico = Path(sys.argv[0]).resolve().with_name('Receitas.ico')
                    if ico.is_file():
                        self.root.iconbitmap(default=str(ico))
                self.header_icon = self.app_icon.subsample(8, 8)
        except (OSError, tk.TclError):
            pass

    def style(self):
        size = max(10, min(16, int(self.settings.get('font_size', 11))))
        contrast = self.settings.get('high_contrast', False)
        dark = self.settings.get('theme') == 'dark'
        if dark:
            bg, ink, muted, accent, pale = (
                ('#17131b', '#fff5fc', '#e4cadb', '#ffafdb', '#39283a')
                if contrast
                else ('#241e27', '#f9edf4', '#ceb8c7', '#f4a9d0', '#3d2d3e')
            )
            surface = '#302634'
            border = '#76556d' if contrast else '#594456'
            primary = '#8d3e6b'
            active = '#50364e'
            pressed = '#66435f'
            disabled = '#342d37'
            thumb = '#8c7187'
            trough = '#302633'
            tab = '#302633'
            select = '#65435d'
            warning = '#4c3529'
            error = '#4e2e39'
            success = '#29423b'
            highlight = '#314b3b'
            note = '#ffc28f'
        else:
            bg, ink, muted, accent, pale = (
                ('#ffffff', '#211823', '#453540', '#74204c', '#eed6e3')
                if contrast
                else ('#faf6f3', INK, '#6c5a67', '#9b4770', '#f2e4eb')
            )
            surface = '#ffffff'
            border = '#98778c' if contrast else '#e1d4db'
            primary = accent
            active = '#e9cedd'
            pressed = '#d9adc5'
            disabled = '#eee9ec'
            thumb = '#a6849a' if contrast else '#d5bfcc'
            trough = '#f0e8ed'
            tab = '#eee5e9'
            select = '#e9c7da'
            warning = '#fff0d8'
            error = '#fce1df'
            success = '#e8f2e7'
            highlight = '#e7f1dc'
            note = '#965129'
        self.palette = (bg, ink, muted, accent, pale)
        self.surface = surface
        self.border = border
        self.highlight = highlight
        self.root.configure(bg=bg)
        if not hasattr(self, 'bodyfont'):
            self.bodyfont = tkfont.Font(root=self.root, family='Segoe UI', size=size)
            self.headingfont = tkfont.Font(root=self.root, family='Segoe UI', size=size + 1, weight='bold')
            self.titlefont = tkfont.Font(root=self.root, family='Segoe UI', size=size + 8, weight='bold')
        else:
            self.bodyfont.configure(size=size)
            self.headingfont.configure(size=size + 1)
            self.titlefont.configure(size=size + 8)
        for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
            tkfont.nametofont(name, root=self.root).configure(family='Segoe UI', size=size)
        st = ttk.Style(self.root)
        st.theme_use('clam')
        st.configure(
            '.',
            font=self.bodyfont,
            background=bg,
            foreground=ink,
            fieldbackground=surface,
            bordercolor=border,
            lightcolor=bg,
            darkcolor=bg,
            troughcolor=trough,
            selectbackground=select,
            selectforeground=ink,
        )
        st.configure('TFrame', background=bg)
        st.configure('TLabel', background=bg, foreground=ink)
        st.configure('Title.TLabel', font=self.titlefont, foreground=accent)
        st.configure('Section.TLabel', font=self.headingfont)
        st.configure('Sub.TLabel', foreground=muted)
        st.configure('Warning.TLabel', foreground=note)
        st.configure(
            'TButton',
            width=0,
            padding=(10, 5),
            background=pale,
            borderwidth=1,
            relief='flat',
            bordercolor=pale,
            lightcolor=pale,
            darkcolor=pale,
        )
        st.map(
            'TButton',
            background=[('disabled', disabled), ('pressed', pressed), ('active', active)],
            foreground=[('disabled', muted)],
            bordercolor=[('focus', accent)],
        )
        st.configure(
            'Primary.TButton',
            background=primary,
            foreground='white',
            bordercolor=primary,
            lightcolor=primary,
            darkcolor=primary,
        )
        st.map(
            'Primary.TButton',
            background=[('disabled', disabled), ('pressed', '#6f284c'), ('active', '#84375d')],
            foreground=[('disabled', muted), ('!disabled', 'white')],
            bordercolor=[('focus', accent)],
        )
        st.configure(
            'Treeview',
            rowheight=max(31, size * 3),
            background=surface,
            fieldbackground=surface,
            borderwidth=1,
            bordercolor=border,
            foreground=ink,
        )
        st.map('Treeview', background=[('selected', select)], foreground=[('selected', ink)])
        st.configure(
            'Horizontal.TProgressbar',
            background=accent,
            troughcolor=pale,
            thickness=8,
            borderwidth=0,
            lightcolor=accent,
            darkcolor=accent,
        )
        st.configure('TNotebook', background=bg, borderwidth=0)
        st.configure('TNotebook.Tab', padding=(10, 6), background=tab, foreground=ink)
        st.map('TNotebook.Tab', background=[('selected', pale)], foreground=[('selected', accent)])
        for kind in ('TEntry', 'TCombobox', 'TSpinbox'):
            st.configure(
                kind,
                padding=6,
                fieldbackground=surface,
                foreground=ink,
                bordercolor=border,
                lightcolor=surface,
                darkcolor=surface,
                arrowcolor=accent,
                arrowsize=14,
                insertcolor=ink,
            )
            st.map(
                kind,
                fieldbackground=[('readonly', surface), ('disabled', disabled)],
                foreground=[('disabled', muted), ('readonly', ink)],
                bordercolor=[('focus', accent)],
                selectbackground=select,
                selectforeground=ink,
                background=[('active', active), ('!active', pale)],
            )
        for kind in ('TCheckbutton', 'TRadiobutton'):
            st.configure(
                kind,
                background=bg,
                foreground=ink,
                indicatorbackground=surface,
                indicatorforeground=accent,
                indicatormargin=4,
            )
            st.map(
                kind,
                background=[('active', pale)],
                foreground=[('disabled', muted)],
                indicatorbackground=[('selected', primary), ('!selected', surface)],
                indicatorforeground=[('selected', 'white'), ('!selected', accent)],
            )
        st.configure('TMenubutton', padding=(9, 5), background=pale, borderwidth=0, arrowcolor=accent)
        st.map('TMenubutton', background=[('active', active), ('disabled', disabled)])
        for axis in ('Vertical', 'Horizontal'):
            st.configure(
                axis + '.TScrollbar',
                width=15 if not contrast else 18,
                arrowsize=12,
                background=thumb,
                troughcolor=trough,
                bordercolor=trough,
                lightcolor=thumb,
                darkcolor=thumb,
                arrowcolor=muted,
                relief='flat',
                borderwidth=0,
            )
            st.map(axis + '.TScrollbar', background=[('pressed', accent), ('active', pressed)])
            st.layout(
                axis + '.TScrollbar',
                [
                    (
                        axis + '.Scrollbar.trough',
                        {
                            'sticky': 'nswe',
                            'children': [(axis + '.Scrollbar.thumb', {'sticky': 'nswe', 'expand': True})],
                        },
                    )
                ],
            )
        st.configure('TPanedwindow', background=bg)
        st.configure('Sash', sashthickness=7, gripcount=0)
        for key, value in [
            ('font', self.bodyfont),
            ('background', surface),
            ('foreground', ink),
            ('selectBackground', select),
            ('selectForeground', ink),
        ]:
            self.root.option_add('*TCombobox*Listbox.' + key, value)
        for key, value in [
            ('background', surface),
            ('foreground', ink),
            ('activeBackground', select),
            ('activeForeground', ink),
            ('disabledForeground', muted),
        ]:
            self.root.option_add('*Menu.' + key, value)
        for t in self.text_widgets[:]:
            if t.winfo_exists():
                self.apply_text_style(t)
            else:
                self.text_widgets.remove(t)
        if hasattr(self, 'tree'):
            for tag, color in [
                ('warning', warning),
                ('review', warning),
                ('error', error),
                ('save_error', error),
                ('upload_error', error),
                ('approved', success),
                ('uploaded', success),
                ('saved', success),
            ]:
                self.tree.tag_configure(tag, background=color, foreground=ink)
            self.source.tag_configure('evidence', background=highlight, foreground=ink)
            self.menu.configure(
                background=surface,
                foreground=ink,
                activebackground=select,
                activeforeground=ink,
                disabledforeground=muted,
            )

    def apply_text_style(self, t):
        bg, ink, muted, accent, pale = self.palette
        t.configure(
            font=self.bodyfont,
            bg=self.surface,
            fg=ink,
            insertbackground=ink,
            selectbackground=pale,
            selectforeground=ink,
            highlightthickness=1,
            highlightbackground=self.border,
            highlightcolor=accent,
        )

    def polish_text(self, t):
        self.text_widgets.append(t)
        self.apply_text_style(t)
        t.bind(
            '<Destroy>',
            lambda e: self.text_widgets.remove(t) if e.widget is t and t in self.text_widgets else None,
            add='+',
        )
        return t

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
            font=('Segoe UI', 10),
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

    def pause(self):
        self.stop.set()
        self.stopbtn.configure(state='disabled')
        self.status.set('Pausando: aguardando solicitações em andamento…')

    def choose_date(self):
        self.calendar_window()

    def offer_startup_clear(self):
        if not self.rows and not self.input.get('1.0', 'end-1c').strip():
            return
        self.clear_list(startup=True)

    def clear_list(self, startup=False):
        if self.busy or not self.ensure_history_saved():
            return
        pasted = self.input.get('1.0', 'end-1c')
        if not self.rows and not pasted.strip():
            return
        if not self.check_edits():
            return
        title = 'Continuar ou começar uma nova lista?' if startup else 'Limpar lista'
        message = (
            f'Foram encontradas {len(self.rows)} receita(s) ou links salvos para {day_name(self.iso)}.\n\nDeseja limpar a lista e começar novamente?\n\nSim: limpa a lista. Não: continua de onde parou.'
            if startup
            else 'Limpar os links e as receitas deste dia?'
        )
        message += '\n\nOs documentos não serão apagados. A última lista poderá ser recuperada em Mais opções → Restaurar última lista limpa.'
        if not messagebox.askyesno(title, message, parent=self.root, default=messagebox.NO):
            return
        try:
            backup = self.home / 'cleared' / f'{self.iso}.json'
            if backup.exists():
                atomic_text(
                    self.home / 'cleared-archive' / self.iso / f'{datetime.now():%Y%m%d-%H%M%S-%f}.json',
                    backup.read_text(encoding='utf-8'),
                )
            atomic_json(backup, {'rows': self.rows, 'input': pasted})
            atomic_json(self.statefile(), [])
            try:
                self.draft_path().unlink(missing_ok=True)
            except OSError:  # The saved backup remains authoritative; debounce will retry clearing the draft.
                pass
        except OSError:
            messagebox.showerror(
                'Limpar lista', 'Não foi possível salvar a cópia de segurança. Nada foi limpo.'
            )
            return
        self.rows = []
        self.current = None
        self.input.delete('1.0', 'end')
        self.save_draft()
        self.refresh()
        self.load_editor(None)
        self.refresh_history()
        self.completed_count = 0
        self.progress['value'] = 0
        self.status.set('Lista limpa. Documentos preservados.')

    def restore_list(self):
        if self.busy or not self.ensure_history_saved():
            return
        if self.rows or self.input.get('1.0', 'end-1c').strip():
            messagebox.showinfo(
                'Restaurar lista', 'A lista precisa estar vazia para restaurar sem perder dados.'
            )
            return
        data = load_recoverable(
            self.home / 'cleared' / f'{self.iso}.json', None, clean_cleared, self.recovery_notices
        )
        self.show_recovery()
        if not data:
            return
        atomic_json(self.statefile(), data['rows'])
        self.load_day()
        self.input.insert('1.0', data.get('input', ''))
        self.save_draft()
        self.status.set('Lista restaurada.')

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

    def textbox(self, parent):
        t = tk.Text(
            parent,
            wrap='word',
            height=4,
            width=1,
            font=('Segoe UI', 11),
            bg='white',
            fg=INK,
            relief='flat',
            padx=8,
            pady=8,
            undo=True,
        )
        sb = ttk.Scrollbar(parent, command=t.yview)
        sb.pack(side='right', fill='y')
        t.pack(side='left', fill='both', expand=True)
        t.configure(yscrollcommand=sb.set)
        return self.polish_text(t)

    def show_recovery(self):
        if self.recovery_notices:
            notices = '\n\n'.join(self.recovery_notices)
            self.recovery_notices.clear()
            self.root.after_idle(
                lambda: messagebox.showwarning('Dados recuperados', notices, parent=self.root)
            )

    def draft_path(self):
        return self.home / 'drafts' / f'{self.iso}.json'

    def save_draft(self):
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
            self.draft_id = None
        text = self.input.get('1.0', 'end-1c')
        try:
            if text.strip():
                atomic_json(self.draft_path(), text)
            else:
                self.draft_path().unlink(missing_ok=True)
            return True
        except OSError as exc:
            diagnostic(self.home, exc, 'rascunho')
            self.status.set('Não foi possível salvar os links. Confira o disco e as permissões.')
            return False

    def draft_changed(self, _=None):
        if not self.input.edit_modified():
            return
        self.input.edit_modified(False)
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
        self.draft_id = self.root.after(500, self.save_draft)

    def restore_draft(self):
        draft = load_recoverable(self.draft_path(), '', clean_draft, self.recovery_notices)
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', draft)

    def statefile(self):
        return self.home / 'days' / (self.iso + '.json')

    def persist(self):
        atomic_json(self.statefile(), self.rows)
        self.history_unsaved = False
        self.refresh_history()

    def refresh_history(self):
        values = []
        for path in sorted((self.home / 'days').glob('*.json'), reverse=True):
            try:
                values.append(day_name(date.fromisoformat(path.stem).isoformat()))
            except ValueError:
                continue
        self.historybox.configure(values=values)

    def today(self):
        if self.busy:
            return
        self.dayvar.set(day_name(date.today().isoformat()))
        self.change_day(date.today().isoformat())

    def pick_history(self, _=None):
        if self.busy:
            return
        value = self.historyvar.get()
        self.historyvar.set('Histórico…')
        if value:
            self.dayvar.set(value)
            self.change_day()

    def copy_ingredients(self):
        if self.busy or not self.get():
            return
        value = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not value:
            self.status.set('Não há ingredientes para copiar.')
            return
        # Keep the warning when copying an unapproved, uncertain ingredient list.
        r = self.get()
        if self.editor_dirty or r.get('document_dirty') or needs_warning(r):
            value = 'CONFERIR LISTA:\n' + value
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.status.set('Lista copiada. ♡')

    def open_selected_document(self, event):
        vid = self.tree.identify_row(event.y)
        if vid and vid == self.current:
            r = self.get(vid)
            if r and r.get('file'):
                self.open_document()
            elif r and r['status'] in ('error', 'review', 'save_error', 'upload_error'):
                self.show_note()

    def load_day(self):
        self.rows = load_recoverable(self.statefile(), [], clean_rows, self.recovery_notices)
        self.current = None
        self.editor_dirty = False
        for r in self.rows:
            if r['status'] == 'processing':
                r['status'] = 'pending'
            r.setdefault(
                'extraction_status',
                r['status'] if r['status'] in ('pending', 'grounded', 'review', 'error') else 'review',
            )
            r.setdefault('export_warning', False)
        self.refresh()
        self.load_editor(None)
        if self.rows:
            self.tree.selection_set(self.rows[0]['id'])
            self.load_editor(self.rows[0]['id'])
        self.refresh_history()
        self.status.set(
            f'{len(self.rows)} {"receita" if len(self.rows) == 1 else "receitas"} em {day_name(self.iso)}.'
        )
        self.completed_count = 0
        self.progress['value'] = 0
        self.update_controls()

    def change_day(self, exact=None):
        if self.busy:
            return
        if not self.check_edits() or not self.ensure_history_saved():
            self.dayvar.set(day_name(self.iso))
            return
        try:
            target = exact or datetime.strptime(self.dayvar.get(), '%d-%m-%y').date().isoformat()
        except ValueError:
            messagebox.showerror('Data inválida', 'Use DD-MM-AA, por exemplo 25-11-26.')
            self.dayvar.set(day_name(self.iso))
            return
        if target == self.iso:
            self.dayvar.set(day_name(self.iso))
            return
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
            self.draft_id = None
        draft = self.input.get('1.0', 'end-1c')
        try:
            if draft.strip():
                atomic_json(self.home / 'drafts' / f'{self.iso}.json', draft)
            elif (self.home / 'drafts' / f'{self.iso}.json').exists():
                (self.home / 'drafts' / f'{self.iso}.json').unlink()
            next_draft = load_recoverable(
                self.home / 'drafts' / f'{target}.json', '', clean_draft, self.recovery_notices
            )
            # Preflight history before switching the UI to the new date.
            load_recoverable(self.home / 'days' / f'{target}.json', [], clean_rows, self.recovery_notices)
        except OSError:
            messagebox.showerror(
                'Data', 'Não foi possível salvar os links deste dia. A data não foi alterada.'
            )
            self.dayvar.set(day_name(self.iso))
            return
        self.iso = target
        self.dayvar.set(day_name(self.iso))
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', next_draft)
        self.load_day()
        self.show_recovery()

    def refresh(self):
        ids = {r['id'] for r in self.rows}
        for x in self.tree.get_children():
            if x not in ids:
                self.tree.delete(x)
        for r in self.rows:
            warning = r.get('export_warning', False) and bool(r.get('file'))
            label = LABELS.get(r['status'], r['status'])
            if warning and r['status'] in ('saved', 'uploaded'):
                label = 'Gerada • conferir' if r['status'] == 'saved' else 'No Drive • conferir'
            tag = (
                'warning'
                if (warning or r.get('document_dirty') or r.get('remote_update_required'))
                and r['status'] in ('saved', 'uploaded')
                else r['status']
            )
            if r.get('document_dirty'):
                label = 'Atualizar documento'
            elif r.get('remote_update_required'):
                label = 'Conferir cópia no Drive'
            values = (recipe_title(r['name']) or '(nome do vídeo)', label)
            if self.busy and r['id'] in getattr(self, 'active_ids', set()):
                label = 'Processando…'
                tag = 'processing'
                values = (values[0], label)
            mark = (
                '…'
                if tag == 'processing'
                else '!'
                if tag in ('warning', 'review', 'error', 'save_error', 'upload_error')
                else '✓'
                if tag in ('approved', 'saved', 'uploaded')
                else '•'
                if tag == 'grounded'
                else '○'
            )
            text = f'{mark}  {values[0]}'
            if self.tree.exists(r['id']):
                if (
                    self.tree.item(r['id'], 'text') != text
                    or tuple(self.tree.item(r['id'], 'values')) != values
                    or tuple(self.tree.item(r['id'], 'tags')) != (tag,)
                ):
                    self.tree.item(r['id'], text=text, values=values, tags=(tag,))
            else:
                self.tree.insert('', 'end', iid=r['id'], text=text, values=values, tags=(tag,))
        self.update_counts()
        self.update_controls()

    def update_counts(self):
        pending = sum(r['status'] == 'pending' for r in self.rows)
        warnings = sum(
            bool(
                r.get('export_warning')
                or r.get('document_dirty')
                or r.get('remote_update_required')
                or r['status'] in ('review', 'error', 'save_error', 'upload_error')
            )
            for r in self.rows
        )
        saved = sum(bool(r['file']) for r in self.rows)
        sent = sum(bool(r['uploaded']) for r in self.rows)
        self.counts.set(
            f'{len(self.rows)} {"receita" if len(self.rows) == 1 else "receitas"} · {warnings} {"alerta" if warnings == 1 else "alertas"}'
            + (
                ''
                if self.compact_layout
                else f'\n{pending} a buscar · {saved} {"arquivo" if saved == 1 else "arquivos"}'
            )
        )

    def update_mode(self):
        auto = self.settings['auto_generate']
        self.mode_text.set(
            (
                'Automático · Gere tudo de uma vez. Confira os alertas.'
                if auto
                else 'Revisão · Busque, compare e aprove as listas.'
            )
            + (
                '  |  Configure as chaves de API.'
                if not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'))
                else ''
            )
        )
        self.runbtn.configure(text='Gerar receitas' if auto else 'Buscar ingredientes')
        self.exportbtn.configure(text='Gerar restantes' if auto else 'Gerar aprovadas')
        self.update_controls()

    def update_controls(self):
        if self.busy:
            return
        row = self.get()
        can_export = any(eligible_for_export(r, self.settings['auto_generate']) for r in self.rows)
        for widget, enabled in (
            (
                self.reviewbtn,
                bool(
                    row
                    and row['ingredients']
                    and (row['channel'] or row.get('file'))
                    and (
                        not row.get('file')
                        or row.get('document_dirty')
                        or row.get('export_warning')
                        or self.editor_dirty
                    )
                ),
            ),
            (self.nameentry, bool(row)),
            (self.docbtn, bool(row and row.get('file'))),
            (self.videobtn, bool(row)),
            (self.detailsbtn, bool(row)),
        ):
            widget.configure(state='normal' if enabled else 'disabled')
        self.reviewbtn.configure(
            text='Atualizar documento' if row and row.get('file') else '✓ Conferi e aprovo'
        )
        if row and row.get('file'):
            self.nameentry.configure(state='readonly')
        self.exportbtn.pack_forget()
        self.stopbtn.pack_forget()
        if can_export:
            self.exportbtn.pack(side='right', before=self.activity_label)
        self.docbtn.pack_forget()
        if row and row.get('file'):
            self.docbtn.pack(side='left', padx=6)
        self.menu.entryconfigure(self.menu_actions['next'], state='normal' if self.rows else 'disabled')
        for key in ('note', 'original', 'copy', 'save', 'preview', 'retry', 'remove'):
            self.menu.entryconfigure(self.menu_actions[key], state='normal' if row else 'disabled')
        self.menu.entryconfigure(
            self.menu_actions['remote'],
            state='normal' if row and row.get('remote_update_required') else 'disabled',
        )
        self.menu.entryconfigure(
            self.menu_actions['sync'],
            state='normal'
            if self.settings['drive_mode'] != 'off'
            and any(
                r.get('file') and not r.get('uploaded') and not r.get('document_dirty') for r in self.rows
            )
            else 'disabled',
        )
        self.menu.entryconfigure(
            self.menu_actions['restore'],
            state='normal'
            if not self.rows and (self.home / 'cleared' / f'{self.iso}.json').exists()
            else 'disabled',
        )
        self.ingredients.configure(state='normal' if row else 'disabled')

    def show_note(self):
        r = self.get()
        if r:
            messagebox.showinfo(
                'Detalhes da receita',
                warning_summary(r) + '\n\n' + (r.get('note') or 'Sem observações adicionais.'),
                parent=self.root,
            )

    def show_original(self):
        r = self.get()
        if not r:
            return
        w = tk.Toplevel(self.root)
        w.title('Descrição original do vídeo')
        w.geometry('680x480')
        t = self.textbox(w)
        t.insert('1.0', r['description'])
        t.configure(state='disabled')

    def row_note(self, r):
        return warning_summary(r)

    def next_review(self):
        if self.busy:
            return
        ids = [
            r['id']
            for r in self.rows
            if (not r.get('approved') and not r.get('file'))
            or r.get('export_warning')
            or r.get('document_dirty')
            or r.get('remote_update_required')
        ]
        if not ids:
            self.status.set('Nenhuma receita aguardando conferência.')
            return
        target = ids[(ids.index(self.current) + 1) % len(ids)] if self.current in ids else ids[0]
        self.tree.selection_set(target)
        self.tree.see(target)

    def open_document(self):
        r = self.get()
        if not r or not r.get('file'):
            self.status.set('Selecione uma receita com documento criado.')
            return
        try:
            if not Path(r['file']).is_file():
                raise FileNotFoundError(r['file'])
            open_path(r['file'])
        except OSError:
            messagebox.showerror('Documento', 'Não foi possível abrir o arquivo. Confira a pasta local.')

    def get(self, vid=None):
        return next((r for r in self.rows if r['id'] == (vid or self.current)), None)

    def mark_dirty(self, *_):
        if self.current and not self.loading_editor and not self.busy:
            self.editor_dirty = True
            if self.get() and (self.get()['channel'] or self.get().get('file')):
                self.reviewbtn.configure(state='normal')

    def on_edit(self, *_):
        if self.ingredients.edit_modified():
            self.mark_dirty()
            self.ingredients.edit_modified(False)

    def check_edits(self):
        if not self.editor_dirty:
            return True
        answer = messagebox.askyesnocancel('Alterações não salvas', 'Salvar as alterações da receita atual?')
        if answer is None:
            return False
        if answer:
            return self.save_review()
        self.load_editor(self.current)
        return True

    def select_row(self, _=None):
        selected = self.tree.selection()
        vid = selected[0] if selected else None
        if vid == self.current:
            return
        if not self.check_edits():
            if self.current:
                self.tree.selection_set(self.current)
            return
        self.load_editor(vid)

    def load_editor(self, vid):
        self.loading_editor = True
        self.current = vid
        r = self.get()
        self.name.set(r['name'] if r else '')
        self.channel.set((r['channel'] or 'Canal ainda não consultado') if r else 'Selecione uma receita.')
        self.note.set(self.row_note(r) if r else 'Selecione uma receita à esquerda para comparar as listas.')
        self.note_label.configure(
            style='Warning.TLabel'
            if r
            and (
                r.get('export_warning')
                or r.get('document_dirty')
                or r.get('remote_update_required')
                or r['status'] in ('review', 'error', 'save_error', 'upload_error')
            )
            else 'Sub.TLabel'
        )
        self.detailsbtn.configure(state='normal' if r else 'disabled')
        self.ingredients.configure(state='normal')
        self.ingredients.delete('1.0', 'end')
        self.ingredients.insert('1.0', r['ingredients'] if r else '')
        self.ingredients.edit_modified(False)
        self.source.configure(state='normal')
        self.source.delete('1.0', 'end')
        if r:
            evidence = {x['line'] for x in r['evidence']}
            self.source.tag_configure('evidence', background=self.highlight, foreground=self.palette[1])
            self.source_title.set(
                'Transcrição do vídeo' if r.get('source_kind') == 'transcript' else 'Descrição original'
            )
            self.source.insert(
                '1.0', r.get('transcript', '') if r.get('source_kind') == 'transcript' else r['description']
            )
            for i in evidence:
                self.source.tag_add('evidence', f'{i}.0', f'{i}.end +1c')
        if r and evidence:
            self.source.see(f'{min(evidence)}.0')
        elif r:
            self.source.yview_moveto(0)
        if not r:
            self.source_title.set('Descrição original')
        self.source.configure(state='disabled')
        self.ingredients.edit_reset()
        self.ingredients.edit_modified(False)
        self.editor_dirty = False
        self.loading_editor = False
        if self.busy:
            self.ingredients.configure(state='disabled')
            self.videobtn.configure(state='normal' if r else 'disabled')
            self.docbtn.configure(state='normal' if r and r.get('file') else 'disabled')
        else:
            self.update_controls()

    def paste(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            messagebox.showinfo('Área de transferência', 'Copie o e-mail primeiro.')
            return
        existing = self.input.get('1.0', 'end-1c')
        self.input.insert('end', ('\n' if existing.strip() else '') + text)
        self.input.focus_set()
        self.status.set('Links colados. Clique no botão principal para continuar.')

    def add(self):
        new, dup = parse_email(self.input.get('1.0', 'end'))
        known = {r['id'] for r in self.rows}
        fresh = [r for r in new if r['id'] not in known]
        if not new:
            messagebox.showinfo('Nenhum link', 'Cole links válidos de vídeos do YouTube.')
            return
        previous = self.rows[:]
        self.rows.extend(fresh)
        try:
            self.persist()
        except OSError as exc:
            self.rows = previous
            diagnostic(self.home, exc, 'adicionar links')
            messagebox.showerror(
                'Não foi possível salvar',
                'Confira o espaço e as permissões da pasta de dados. Os links continuam no campo.',
            )
            return False
        self.refresh()
        self.status.set(
            f'{len(fresh)} adicionada(s); {dup + len(new) - len(fresh)} duplicada(s) ignorada(s).'
        )
        if fresh and not self.current:
            self.tree.selection_set(fresh[0]['id'])
            self.tree.see(fresh[0]['id'])
            self.load_editor(fresh[0]['id'])
        self.input.delete('1.0', 'end')
        self.save_draft()
        return True

    def remove(self):
        r = self.get()
        if not r or not self.check_edits():
            return
        if not messagebox.askyesno(
            'Remover receita',
            'Remover esta receita da lista do dia? Documentos já criados não serão apagados.',
        ):
            return
        previous = self.rows[:]
        self.rows.remove(r)
        try:
            self.persist()
        except OSError as exc:
            self.rows = previous
            diagnostic(self.home, exc, 'remover receita')
            messagebox.showerror(
                'Não foi possível remover', 'Confira o espaço e as permissões. A receita foi mantida.'
            )
            return
        self.current = None
        self.refresh()
        self.load_editor(None)

    def save_review(self):
        r = self.get()
        if not r or self.busy:
            return False
        name = self.name.get().strip()
        ing = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not name:
            messagebox.showwarning('Nome necessário', 'Digite o nome da receita.')
            return False
        previous = copy.deepcopy(r)
        if name != r['name'] or ing != r['ingredients']:
            if r.get('file'):
                if name != r['name']:
                    messagebox.showwarning(
                        'Nome do documento',
                        'O nome de uma receita já exportada não pode ser alterado aqui. Renomeie no Word/Drive se necessário.',
                    )
                    return False
                if 'document_ingredients' not in r:
                    r.update(snapshot(r))
                r.update(
                    ingredients=ing,
                    approved=False,
                    document_dirty=(ing != r['document_ingredients']),
                    extraction_status='review',
                    note='Lista editada manualmente. Use Atualizar documento para aplicar as alterações ao arquivo existente.',
                )
                if not r['document_dirty']:
                    r['approved'] = r.get('document_approved', False)
                    r['extraction_status'] = r.get(
                        'document_extraction_status', 'review' if r.get('export_warning') else 'grounded'
                    )
                    r['note'] = 'A lista corresponde novamente ao documento salvo.'
            else:
                r.update(
                    name=name,
                    ingredients=ing,
                    approved=False,
                    status='review',
                    extraction_status='review',
                    export_warning=False,
                    note='Lista ou nome editado manualmente. Confira no vídeo antes de aprovar.',
                )
        try:
            self.persist()
        except OSError as exc:
            r.clear()
            r.update(previous)
            diagnostic(self.home, exc, 'salvar revisão')
            messagebox.showerror(
                'Não foi possível salvar',
                'Confira o espaço e as permissões. Suas alterações continuam no editor.',
            )
            return False
        self.editor_dirty = False
        self.refresh()
        self.note.set(self.row_note(r))
        self.note_label.configure(
            style='Warning.TLabel'
            if r.get('document_dirty') or r.get('export_warning') or r['status'] == 'review'
            else 'Sub.TLabel'
        )
        return True

    def approve(self):
        if self.get() and self.get().get('file'):
            self.update_document()
            return
        if not self.save_review():
            return
        r = self.get()
        if not r['channel'] or not r['ingredients'].strip():
            messagebox.showwarning(
                'Informações incompletas',
                'Busque os dados do vídeo e preencha os ingredientes antes de aprovar.',
            )
            return
        # The explicitly labelled approval button is the human confirmation.
        previous = copy.deepcopy(r)
        r['approved'] = True
        r['status'] = 'uploaded' if r['uploaded'] else 'saved' if r['file'] else 'approved'
        try:
            self.persist()
        except OSError as exc:
            r.clear()
            r.update(previous)
            diagnostic(self.home, exc, 'aprovar')
            messagebox.showerror(
                'Não foi possível aprovar', 'Confira o espaço e as permissões. Tente novamente.'
            )
            return
        self.refresh()
        self.status.set('Receita aprovada. Gere os documentos quando terminar.')
        children = self.tree.get_children()
        idx = children.index(r['id'])
        next_id = next(
            (
                x
                for x in children[idx + 1 :] + children[:idx]
                if not self.get(x)['approved']
                and (
                    self.get(x).get('export_warning')
                    or (
                        not self.get(x).get('file') and self.get(x)['status'] not in ('pending', 'processing')
                    )
                )
            ),
            None,
        )
        if next_id:
            self.tree.selection_set(next_id)
            self.tree.see(next_id)

    def update_document(self):
        r = self.get()
        if not r or not r.get('file') or self.busy:
            return
        if not self.save_review():
            return
        if not r['ingredients'].strip():
            messagebox.showwarning('Lista vazia', 'Preencha os ingredientes antes de atualizar.')
            return
        if not (r.get('document_dirty') or r.get('export_warning')):
            return
        remote = r.get('uploaded', '')
        detail = (
            '\nA cópia sincronizada também será atualizada se a lista original corresponder.'
            if remote and not remote.startswith(('http://', 'https://'))
            else '\nA versão no Google Drive não será substituída automaticamente; atualize-a manualmente.'
            if remote
            else ''
        )
        if not messagebox.askyesno(
            'Atualizar documento',
            'Confirmar que você conferiu os ingredientes? O aplicativo substituirá SOMENTE a lista de ingredientes e removerá o alerta. O modo de preparo e o restante do documento serão preservados. Uma cópia de segurança será criada.'
            + detail
            + '\n\nFeche o documento no Word antes de continuar.',
            parent=self.root,
        ):
            return
        if 'document_ingredients' not in r:
            r.update(snapshot(r))
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and not r.get('uploaded')
        )
        self.start([r], self.update_worker)

    def update_worker(self, rows, s, k, iso):
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name']))
            try:
                backup_dir = self.home / 'document-backups' / iso
                backup = update_ingredient_section(r['file'], r, backup_dir, bullets=s['ingredient_bullets'])
            except Exception as exc:
                diagnostic(self.home, exc, 'atualizar documento')
                r['note'] = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    else 'Não foi possível atualizar o documento. Feche o Word, confira permissões e espaço em disco e tente novamente.'
                )
                self.events.put(('notice', r['note']))
                self.emit(r)
                continue
            remote = r.get('uploaded', '')
            remote_issue = ''
            if remote:
                if remote.startswith(('http://', 'https://')):
                    remote_issue = 'Atualize a lista também no documento do Google Drive: ' + remote
                else:
                    try:
                        if Path(remote).resolve() != Path(r['file']).resolve():
                            update_ingredient_section(
                                remote, r, backup_dir / 'drive', bullets=s['ingredient_bullets']
                            )
                    except Exception as exc:
                        diagnostic(self.home, exc, 'atualizar cópia Drive')
                        remote_issue = (
                            'A cópia sincronizada não foi alterada. Feche o Word, abra a cópia do Drive e atualize a lista manualmente: '
                            + remote
                        )
            r.update(
                approved=True,
                export_warning=False,
                status='uploaded' if remote else 'saved',
                remote_update_required=bool(remote_issue),
                note='Ingredientes atualizados. Cópia de segurança: '
                + backup
                + (' | ' + remote_issue if remote_issue else ''),
            )
            r.update(snapshot(r, bullets=s['ingredient_bullets']))
            self.emit(r)
            if remote_issue:
                self.events.put(('notice', remote_issue))

    def confirm_remote(self):
        r = self.get()
        if self.busy or not r or not r.get('remote_update_required'):
            return
        if not messagebox.askyesno(
            'Cópia do Drive',
            'Você já conferiu e atualizou a lista na cópia do Google Drive? Isso apenas remove o lembrete; nenhum arquivo será alterado.',
            parent=self.root,
        ):
            return
        previous = copy.deepcopy(r)
        r['remote_update_required'] = False
        try:
            self.persist()
        except OSError as exc:
            r.update(previous)
            diagnostic(self.home, exc, 'conferir cópia')
            messagebox.showerror('Histórico', 'Não foi possível salvar. Tente novamente.')
            return
        self.refresh()
        self.note.set(self.row_note(r))

    def video(self):
        r = self.get()
        if r and r['id']:
            try:
                if not webbrowser.open('https://www.youtube.com/watch?v=' + r['id']):
                    raise OSError('browser unavailable')
            except (OSError, webbrowser.Error):
                messagebox.showerror(
                    'Navegador',
                    'Não foi possível abrir o navegador. Configure um navegador padrão ou copie o link: https://www.youtube.com/watch?v='
                    + r['id'],
                )

    def preview(self):
        r = self.get()
        if not r:
            return
        draft = dict(r, name=self.name.get(), ingredients=self.ingredients.get('1.0', 'end-1c'))
        if self.editor_dirty:
            draft.update(approved=False, extraction_status='review')
        w = tk.Toplevel(self.root)
        w.title('Prévia do documento')
        w.geometry('680x650')
        t = self.textbox(w)
        t.insert(
            '1.0',
            render_template(
                draft,
                self.settings['template'],
                self.iso,
                warning=(
                    draft.get('export_warning', False)
                    or (self.settings['auto_generate'] and needs_warning(draft))
                ),
                author=self.settings['author'],
                formatting=self.settings,
            ),
        )
        t.configure(state='disabled')

    def ensure_history_saved(self):
        if not self.history_unsaved:
            return True
        try:
            self.persist()
            return True
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico pendente')
            messagebox.showerror(
                'Histórico não salvo',
                'Ainda há resultados sem salvar. Libere espaço ou corrija as permissões e tente novamente.',
            )
            return False

    def save_history(self):
        if self.busy:
            return
        try:
            self.persist()
            self.status.set('Histórico salvo.')
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico manual')
            messagebox.showerror('Histórico', 'Não foi possível salvar. Confira o disco e as permissões.')

    def open_folder(self):
        p = Path(self.settings['output']).expanduser() / day_name(self.iso)
        try:
            p.mkdir(parents=True, exist_ok=True)
            open_path(p)
        except OSError:
            messagebox.showerror('Pasta', 'Não foi possível abrir a pasta:\n' + str(p))

    def start(self, items, worker):
        if self.busy or not items or not self.check_edits() or not self.ensure_history_saved():
            self.auto_after_process = False
            self.auto_after_export = False
            return
        self.active_ids = set()
        self.worker_notices = []
        self.busy = True
        self.tree.configure(selectmode='browse')
        self.progress_failed = False
        self.stage = worker.__name__
        self.stop.clear()
        self.completed_count = 0
        self.progress.configure(maximum=len(items), value=0)
        self.status.set(
            {
                'process_worker': f'Buscando {len(items)} receita(s)…',
                'export_worker': f'Criando {len(items)} documento(s)…',
                'upload_worker': f'Enviando {len(items)} documento(s)…',
                'update_worker': 'Atualizando documento…',
            }.get(self.stage, 'Processando…')
        )
        self.input.configure(state='disabled')
        self.ingredients.configure(state='disabled')
        for w in self.lockables:
            w.configure(state='disabled')
        self.exportbtn.pack_forget()
        self.stopbtn.pack(side='right', before=self.activity_label)
        self.stopbtn.configure(state='normal')
        snapshots = copy.deepcopy(items)
        settings = copy.deepcopy(self.settings)
        keys = dict(self.keys)
        iso = self.iso
        self.checkpoint_rows = copy.deepcopy(self.rows)
        self.checkpoint_index = {r['id']: r for r in self.checkpoint_rows}
        self.checkpoint_path = self.statefile()

        def run():
            try:
                worker(snapshots, settings, keys, iso)
            except Exception as e:
                diagnostic(self.home, e, 'processamento')
                self.events.put(
                    (
                        'notice',
                        str(e)
                        if isinstance(e, ServiceError)
                        else 'Erro inesperado. Os documentos já salvos foram preservados. Consulte runtime.log em Mais opções → Abrir pasta de dados. ('
                        + type(e).__name__
                        + ')',
                    )
                )
            finally:
                self.events.put(('done', None))

        threading.Thread(target=run, daemon=True).start()

    def emit(self, r):
        # Only the background coordinator calls this; fsync never blocks Tk's event loop.
        self.checkpoint_index[r['id']].update(r)
        try:
            atomic_json(self.checkpoint_path, self.checkpoint_rows)
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico')
            self.stop.set()
            self.events.put(
                (
                    'history_failed',
                    'Não foi possível salvar o histórico. Confira o espaço em disco e as permissões. Os resultados desta sessão ainda estão na tela; use Salvar histórico em Mais opções após corrigir o problema.',
                )
            )
        self.events.put(('row', r))

    def process_worker(self, rows, s, k, iso):
        try:
            snippets = youtube([r['id'] for r in rows], k.get('YOUTUBE_API_KEY'))
        except ServiceError as e:
            for r in rows:
                if self.stop.is_set():
                    break
                r.update(
                    status='error',
                    note=str(e)
                    + (
                        ' Lista e documento anteriores preservados.'
                        if r.get('ingredients') or r.get('file')
                        else ''
                    ),
                )
                if not r.get('ingredients') and not r.get('file'):
                    r.update(extraction_status='error', approved=False)
                self.emit(r)
            return

        def one(r):
            sn = snippets.get(r['id'])
            previous = copy.deepcopy(r)
            try:
                if not sn:
                    raise ServiceError('Vídeo indisponível, privado ou removido.')
                r.update(
                    channel=sn.get('channelTitle', ''),
                    description=sn.get('description', ''),
                    video_title=sn.get('title', ''),
                    source_kind='description',
                    transcript='',
                    issues=[],
                )
                if not r['name']:
                    r['name'] = r['video_title']
                result = extract(r, s, k.get('GROQ_API_KEY'))
                result = fallback(r, result, s, k.get('GROQ_API_KEY'), extract)
                if not result['ingredients'] and previous.get('ingredients'):
                    raise ServiceError(
                        'Nova extração sem ingredientes; lista anterior preservada. Confira o vídeo e tente novamente.'
                    )
                r.update(result)
                if not r['channel'] or not r['name']:
                    r['status'] = 'review'
                    r['note'] += ' | Nome ou canal ausente.'
                r['extraction_status'] = r['status']
                if previous.get('file'):
                    # Re-extraction is only a proposed edit when a document exists.
                    # The exported version remains addressable and is never overwritten here.
                    if 'document_ingredients' not in previous:
                        r.update(snapshot(previous))
                    r.update(
                        approved=False,
                        document_dirty=True,
                        status='uploaded' if previous.get('uploaded') else 'saved',
                    )
                    r['note'] += (
                        ' | Nova busca concluída. Confira e clique em Atualizar documento para aplicar.'
                    )
                else:
                    r.update(
                        approved=False,
                        file='',
                        uploaded='',
                        export_warning=False,
                        document_dirty=False,
                        remote_update_required=False,
                    )
            except ServiceError as e:
                if previous.get('ingredients') or previous.get('file'):
                    r.update(previous)
                    r.update(status='error', note=str(e) + ' Lista e documento anteriores preservados.')
                else:
                    r.update(status='error', note=str(e), approved=False)
            except Exception as e:
                diagnostic(self.home, e, 'extração')
                r.update(previous)
                r.update(
                    status='error',
                    note='Falha inesperada na extração. Consulte runtime.log na pasta de dados ('
                    + type(e).__name__
                    + ').',
                )
            if r['status'] in ('grounded', 'review') or (
                r['status'] == 'error' and not (previous.get('ingredients') or previous.get('file'))
            ):
                r['extraction_status'] = r['status']
            return r

        workers = max(1, min(6, int(s.get('workers', 3))))
        remaining = iter(rows)
        active = {}
        completed = 0
        with (
            ThreadPoolExecutor(max_workers=min(8, workers * 2), thread_name_prefix='leitura') as reading_pool,
            ThreadPoolExecutor(max_workers=workers, thread_name_prefix='receita') as pool,
        ):
            s['_reading_pool'] = (
                reading_pool if not s.get('cleanup_pass', False) and s.get('parallel_checks', True) else None
            )

            def fill():
                while not self.stop.is_set() and len(active) < workers:
                    r = next(remaining, None)
                    if r is None:
                        break
                    active[pool.submit(one, r)] = r['id']
                    self.events.put(('active', r['id']))

            fill()
            while active:
                self.events.put(
                    ('working', f'{completed}/{len(rows)} concluídas · {len(active)} em andamento')
                )
                done, _ = wait(active, return_when=FIRST_COMPLETED)
                for future in done:
                    active.pop(future)
                    self.emit(future.result())
                    completed += 1
                fill()

    def process(self):
        if self.root.grab_current() is not None:
            return
        if self.busy or not self.check_edits():
            return
        if self.input.get('1.0', 'end').strip() and not self.add():
            return
        if not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')) and any(
            r['status'] in ('pending', 'error') for r in self.rows
        ):
            if self.settings['auto_generate']:
                if not messagebox.askyesno(
                    'Chaves de API ausentes',
                    'Uma ou mais chaves não foram configuradas. As receitas poderão ficar sem ingredientes e receberão CONFERIR LISTA:. Gerar assim mesmo?',
                    parent=self.root,
                ):
                    return
            else:
                if messagebox.askyesno(
                    'Chaves de API',
                    'Uma ou mais chaves de API não foram configuradas. Abrir o guia de configuração?',
                    parent=self.root,
                ):
                    self.onboarding()
                return
        rows = [r for r in self.rows if r['status'] in ('pending', 'error') and not r['file']]
        if not rows:
            if self.settings['auto_generate'] and any(eligible_for_export(r, True) for r in self.rows):
                self.export()
                return
            messagebox.showinfo(
                'Tudo em dia',
                'Não há links pendentes. Para refazer uma lista, selecione a receita e use Refazer extração.',
            )
            return
        self.auto_after_process = self.settings['auto_generate']
        self.start(rows, self.process_worker)

    def retry(self):
        r = self.get()
        if not r:
            return
        if r['approved'] or r['ingredients'] or r['file']:
            if not messagebox.askyesno(
                'Refazer extração',
                'A busca substituirá a lista no aplicativo se encontrar ingredientes. Documentos existentes serão preservados até você confirmar Atualizar documento. Continuar?',
            ):
                return
        if not self.check_edits():
            return
        self.auto_after_process = self.settings['auto_generate']
        self.start([r], self.process_worker)

    def export_worker(self, rows, s, k, iso):
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            try:
                warning = needs_warning(r)
                r['file'] = save_document(
                    r,
                    s['template'],
                    iso,
                    s['output'],
                    automatic=s['auto_generate'],
                    author=s['author'],
                    formatting=s,
                )
                r['status'] = 'saved'
                r['export_warning'] = warning
                r.update(snapshot(r, bullets=s['ingredient_bullets']))
                if not warning:
                    r['note'] = 'Documento local criado.'
            except Exception as exc:
                diagnostic(self.home, exc, 'exportação')
                r['status'] = 'save_error'
                r['note'] = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    else 'Não foi possível salvar o documento. Confira espaço, permissões e pasta local; tente Gerar restantes/aprovadas.'
                )
            self.emit(r)

    def export(self):
        if self.busy or not self.check_edits():
            return
        rows = [r for r in self.rows if eligible_for_export(r, self.settings['auto_generate'])]
        if not rows:
            messagebox.showinfo(
                'Gerar documentos',
                'Não há receitas prontas para gerar. Busque ingredientes ou aprove as listas primeiro.',
            )
            return
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and rows
        )
        self.start(rows, self.export_worker)

    def upload_worker(self, rows, s, k, iso):
        # Reuse one authenticated Drive client for the entire batch.
        drive = None
        if s['drive_mode'] == 'api':
            try:
                drive = connect_drive(s, self.token)
            except ServiceError as exc:
                for r in rows:
                    if self.stop.is_set():
                        break
                    r.update(
                        status='upload_error',
                        note=(r.get('note', '') + ' | ' if r.get('export_warning') else '') + str(exc),
                    )
                    self.emit(r)
                return
        try:
            self.upload_rows(rows, s, k, iso, drive)
        finally:
            if drive is not None:
                try:
                    drive.close()
                except Exception as exc:
                    diagnostic(self.home, exc, 'encerrar Drive')

    def upload_rows(self, rows, s, k, iso, drive):
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            try:
                if not Path(r['file']).is_file():
                    raise ServiceError('Documento local não encontrado.')
                old_note = r.get('note', '')
                r['uploaded'] = (
                    sync_local(r['file'], s['sync_path'], iso)
                    if s['drive_mode'] == 'sync'
                    else upload_drive(r['file'], s, iso, self.token, r['id'], drive=drive)
                )
                r['status'] = 'uploaded'
                r['note'] = (
                    'Copiado para pasta sincronizada (envio à nuvem depende do Drive).'
                    if s['drive_mode'] == 'sync'
                    else 'Arquivo enviado ao Google Drive.'
                )
                if r.get('export_warning'):
                    r['note'] = old_note + ' | ' + r['note']
            except (ServiceError, OSError) as e:
                r['status'] = 'upload_error'
                detail = (
                    str(e) if isinstance(e, ServiceError) else 'Falha ao copiar. Documento local preservado.'
                )
                old = r.get('note', '') if r.get('export_warning') else ''
                r['note'] = old if detail in old else ' | '.join(filter(None, [old, detail]))
            self.emit(r)

    def upload(self):
        if self.settings['drive_mode'] == 'off':
            messagebox.showinfo('Google Drive', 'Escolha o modo de envio em Configurações.')
            return
        rows = [r for r in self.rows if r['file'] and not r['uploaded'] and not r.get('document_dirty')]
        if not rows:
            messagebox.showinfo(
                'Google Drive', 'Não há documentos prontos para envio. Atualize primeiro as listas editadas.'
            )
            return
        self.start(rows, self.upload_worker)

    def poll(self):
        try:
            for _ in range(24):
                kind, val = self.events.get_nowait()
                if kind == 'row':
                    self.active_ids.discard(val['id'])
                    old = self.get(val['id'])
                    old.update(val)
                    self.refresh()
                    self.completed_count += 1
                    if self.settings.get('reduce_motion'):
                        self.progress['value'] = self.completed_count
                    if self.current == val['id']:
                        self.load_editor(self.current)
                elif kind == 'active':
                    self.active_ids.add(val)
                    self.refresh()
                elif kind == 'working':
                    self.status.set(
                        {
                            'process_worker': 'Buscando: ',
                            'export_worker': 'Gerando: ',
                            'upload_worker': 'Enviando: ',
                            'update_worker': 'Atualizando: ',
                        }.get(self.stage, 'Processando: ')
                        + val
                    )
                elif kind in ('notice', 'history_failed'):
                    self.progress_failed = True
                    if kind == 'history_failed':
                        self.history_unsaved = True
                    if val not in self.worker_notices:
                        self.worker_notices.append(val)
                elif kind == 'done':
                    self.active_ids.clear()
                    self.busy = False
                    self.progress['value'] = self.completed_count
                    self.tree.configure(selectmode='browse')
                    self.stopbtn.configure(state='disabled')
                    self.ingredients.configure(state='normal')
                    self.input.configure(state='normal')
                    for w in self.lockables:
                        w.configure(state='normal')
                    self.historybox.configure(state='readonly')
                    sel = self.tree.selection()
                    self.load_editor(sel[0] if sel else self.current)
                    n = sum(
                        r['status'] in ('review', 'error', 'save_error', 'upload_error')
                        or r.get('export_warning', False)
                        or r.get('document_dirty')
                        or r.get('remote_update_required')
                        or (r['status'] == 'grounded' and not self.settings['auto_generate'])
                        for r in self.rows
                    )
                    pending = sum(r['status'] == 'pending' for r in self.rows)
                    saved = sum(bool(r['file']) for r in self.rows)
                    sent = sum(bool(r['uploaded']) for r in self.rows)
                    self.status.set(
                        (
                            'Etapa com falhas. '
                            if self.progress_failed
                            else 'Pausado. '
                            if self.stop.is_set()
                            else 'Etapa concluída. '
                        )
                        + f'{n} para conferir ou com erro · {saved} documentos.'
                    )
                    self.refresh_history()
                    self.update_controls()
                    if self.worker_notices:
                        notice = '\n\n'.join(self.worker_notices)
                        self.worker_notices = []
                        self.root.after_idle(
                            lambda text=notice: messagebox.showwarning('Atenção', text, parent=self.root)
                        )
                    if self.auto_after_process:
                        self.auto_after_process = False
                        if (
                            not self.stop.is_set()
                            and not self.progress_failed
                            and any(eligible_for_export(r, True) for r in self.rows)
                        ):
                            self.export()
                    elif self.auto_after_export:
                        self.auto_after_export = False
                        if (
                            not self.stop.is_set()
                            and not self.progress_failed
                            and any(
                                r['file'] and not r['uploaded'] and not r.get('document_dirty')
                                for r in self.rows
                            )
                        ):
                            self.upload()
        except queue.Empty:
            pass
        except OSError:
            messagebox.showerror(
                'Erro ao salvar histórico',
                'Não foi possível gravar o histórico local. Confira o espaço em disco.',
            )
        finally:
            self.poll_id = self.root.after(80, self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo(
                'Processamento em andamento',
                'Use Pausar e aguarde a operação atual terminar antes de fechar.',
            )
            return
        if self.check_edits() and self.ensure_history_saved():
            if not self.save_draft() and not messagebox.askyesno(
                'Links não salvos', 'Não foi possível salvar os links. Fechar mesmo assim?'
            ):
                return
            # Cancel pending layout, draft, guide and dialog callbacks before destroying Tk.
            for callback in self.root.tk.splitlist(self.root.tk.call('after', 'info')):
                try:
                    self.root.after_cancel(callback)
                except tk.TclError:
                    pass
            self.root.destroy()

    def adjust_access_size(self):
        size = self.settings.get('font_size', 11)
        if size >= 14:
            width = min(self.root.winfo_screenwidth() - 50, max(self.root.winfo_width(), 1050))
            height = min(self.root.winfo_screenheight() - 70, max(self.root.winfo_height(), 720))
            self.root.geometry(f'{width}x{height}')

    def settings_window(self, tab=None):
        if self.busy:
            return
        if getattr(self, 'intro_dialog', None) and self.intro_dialog.winfo_exists():
            self.intro_dialog.lift()
            return
        if getattr(self, 'settings_dialog', None) and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return
        w = tk.Toplevel(self.root)
        self.settings_dialog = w
        w.title('Configurações')
        w.geometry(
            f'{min(820, self.root.winfo_screenwidth() - 60)}x{min(690, self.root.winfo_screenheight() - 80)}'
        )
        w.transient(self.root)
        w.grab_set()
        outer = ttk.Frame(w, padding=14)
        outer.pack(fill='both', expand=True)
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(8, 0))
        tabs = ttk.Notebook(outer)
        tabs.pack(fill='both', expand=True)

        def page(label):
            shell = ttk.Frame(tabs)
            tabs.add(shell, text=label)
            canvas = tk.Canvas(shell, bg=self.palette[0], highlightthickness=0)
            bar = ttk.Scrollbar(shell, orient='vertical', command=canvas.yview)
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            canvas.configure(yscrollcommand=bar.set)
            content = ttk.Frame(canvas, padding=14)
            item = canvas.create_window((0, 0), window=content, anchor='nw')
            content.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<Configure>', lambda e: canvas.itemconfigure(item, width=e.width))

            def wheel(e):
                if isinstance(e.widget, (tk.Text, ttk.Combobox, ttk.Spinbox)):
                    return
                delta = -1 if getattr(e, 'num', 0) == 4 or getattr(e, 'delta', 0) > 0 else 1
                canvas.yview_scroll(delta, 'units')
                return 'break'

            def bind_children(widget):
                widget.bind('<MouseWheel>', wheel, add='+')
                widget.bind('<Button-4>', wheel, add='+')
                widget.bind('<Button-5>', wheel, add='+')
                for child in widget.winfo_children():
                    bind_children(child)

            w.after_idle(lambda: bind_children(shell))
            return content

        general = page('Rotina')
        documents = page('Documentos')
        access = page('Aparência')
        ai = page('IA e revisão')
        drive = page('Google Drive')
        adv = page('Avançado')
        if tab is not None:
            tabs.select(tab)
        vals = {}

        def field(parent, key, label, chooser=None, secret=False, initial=None):
            ttk.Label(parent, text=label).pack(anchor='w', pady=(9, 3))
            row = ttk.Frame(parent)
            row.pack(fill='x')
            v = tk.StringVar(value=self.settings.get(key, '') if initial is None else initial)
            vals[key] = v
            entry = ttk.Entry(row, textvariable=v, show='•' if secret else '')
            entry.pack(side='left', fill='x', expand=True)
            if secret and os.getenv(key):
                entry.configure(state='readonly')
                ttk.Label(
                    parent,
                    text='Chave definida no ambiente; altere-a fora do aplicativo.',
                    style='Sub.TLabel',
                ).pack(anchor='w')
            if chooser:
                ttk.Button(
                    row, text='Escolher…', command=lambda: (lambda p: v.set(p) if p else None)(chooser())
                ).pack(side='right', padx=5)
            return v

        field(
            general,
            'author',
            'Nome de quem escreve as receitas (crédito no documento; deixe em branco para não incluir)',
        )
        field(general, 'output', 'Pasta local para as receitas', filedialog.askdirectory)
        ttk.Label(
            general,
            text='As pastas diárias são criadas automaticamente. Só a ação Atualizar documento pode modificar um arquivo existente, após sua confirmação e com cópia de segurança.',
            wraplength=610,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=8)
        ttk.Label(documents, text='Formatação do Word', style='Section.TLabel').pack(anchor='w')
        ttk.Label(
            documents,
            text='Os nomes das receitas usam espaços e inicial maiúscula. As opções abaixo são aplicadas localmente, sem IA, a novos documentos.',
            style='Sub.TLabel',
            wraplength=610,
        ).pack(anchor='w', pady=(4, 12))
        for key, label in [
            ('ingredient_bullets', 'Usar marcadores na lista de ingredientes (•)'),
            ('video_hyperlinks', 'Criar links clicáveis para o vídeo e a referência'),
            ('channel_on_next_line', 'Nome do canal na linha abaixo do link'),
            ('social_hyperlink', 'Criar link clicável no perfil'),
        ]:
            v = tk.BooleanVar(value=self.settings[key])
            vals[key] = v
            ttk.Checkbutton(documents, text=label, variable=v).pack(anchor='w', pady=5)
        ttk.Label(documents, text='Divulgação nas redes sociais (opcional)', style='Section.TLabel').pack(
            anchor='w', pady=(18, 0)
        )
        ttk.Label(
            documents,
            text='Deixe o perfil em branco para não incluir a divulgação nos documentos.',
            style='Sub.TLabel',
            wraplength=610,
        ).pack(anchor='w', pady=(4, 0))
        field(documents, 'social_handle', 'Perfil (ex.: @seu_perfil)')
        field(documents, 'social_url', 'Endereço do perfil (opcional, começa com https://)')
        field(documents, 'social_text', 'Texto de divulgação (use $SocialHandle$ no lugar do perfil)')
        preview_social = tk.StringVar(master=w)

        def refresh_social(*_):
            handle = vals['social_handle'].get().strip()
            preview_social.set(
                vals['social_text'].get().replace('$SocialHandle$', handle) if handle else '(sem divulgação)'
            )

        for key in ('social_text', 'social_handle'):
            vals[key].trace_add('write', refresh_social)
        refresh_social()
        ttk.Label(documents, text='Prévia da divulgação', style='Section.TLabel').pack(
            anchor='w', pady=(12, 4)
        )
        ttk.Label(documents, textvariable=preview_social, wraplength=570, justify='left').pack(
            anchor='w', fill='x'
        )
        ttk.Label(
            documents,
            text='O modelo do documento usa $SocialText$ para inserir a divulgação. O texto ao redor do @ não vira link. Arquivos existentes não são renomeados nem alterados automaticamente.',
            style='Sub.TLabel',
            wraplength=610,
        ).pack(anchor='w', pady=12)
        ttk.Button(
            documents,
            text='Restaurar padrões de formatação',
            command=lambda: [vals[k].set(FORMAT_DEFAULTS[k]) for k in FORMATTING_KEYS],
        ).pack(anchor='w', pady=6)
        automatic = tk.BooleanVar(value=self.settings['auto_generate'])
        vals['auto_generate'] = automatic
        ttk.Checkbutton(general, text='Gerar automaticamente, sem aprovação manual', variable=automatic).pack(
            anchor='w', pady=(18, 5)
        )
        ttk.Label(
            general,
            text='Listas incompletas, duvidosas ou com erro recebem CONFERIR LISTA: antes dos ingredientes. Se não houver itens comprovados, o campo fica vazio. A verificação da IA continua ativa.',
            wraplength=610,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=(0, 10))
        mode = tk.StringVar(value=self.settings['drive_mode'])
        vals['drive_mode'] = mode
        for val, label in [
            ('off', 'Desativado'),
            ('sync', 'Pasta do Google Drive para computador (mais simples)'),
            ('api', 'Google Drive API (envio direto)'),
        ]:
            ttk.Radiobutton(drive, text=label, value=val, variable=mode).pack(anchor='w', pady=3)
        field(drive, 'sync_path', 'Pasta sincronizada pelo Google Drive', filedialog.askdirectory)
        field(
            drive,
            'oauth_file',
            'JSON OAuth de aplicativo para computador',
            lambda: filedialog.askopenfilename(filetypes=[('JSON', '*.json')]),
        )
        field(drive, 'drive_parent', 'ID ou link da pasta (vazio: cria Receitas no Meu Drive)')
        au = tk.BooleanVar(value=self.settings['auto_upload'])
        vals['auto_upload'] = au
        ttk.Checkbutton(drive, text='Enviar automaticamente após gerar documentos', variable=au).pack(
            anchor='w', pady=4
        )
        convert = tk.BooleanVar(value=self.settings['drive_convert'])
        vals['drive_convert'] = convert
        ttk.Checkbutton(drive, text='Converter para Google Docs (modo API)', variable=convert).pack(
            anchor='w', pady=6
        )

        def auth():
            local = dict(self.settings)
            local.update({k: v.get() for k, v in vals.items() if k in self.settings})
            authbtn.configure(state='disabled')
            msg.set('Autorização no navegador…')
            results = queue.Queue()

            def run():
                try:
                    client = connect_drive(local, self.token, True)
                    client.close()
                    results.put('Conta conectada com sucesso.')
                except ServiceError as e:
                    results.put(str(e))
                except Exception as exc:
                    diagnostic(self.home, exc, 'autorização Drive')
                    results.put('Não foi possível concluir a conexão. Confira runtime.log e tente novamente.')

            def check():
                try:
                    msg.set(results.get_nowait())
                    authbtn.configure(state='normal')
                except queue.Empty:
                    if w.winfo_exists():
                        w.after(200, check)

            threading.Thread(target=run, daemon=True).start()
            w.after(200, check)

        authbtn = ttk.Button(drive, text='Conectar conta no navegador', command=auth)
        authbtn.pack(anchor='w')
        msg = tk.StringVar()
        ttk.Label(drive, textvariable=msg, wraplength=600).pack(anchor='w')
        field(
            adv,
            'YOUTUBE_API_KEY',
            'Chave YouTube Data API',
            secret=True,
            initial=self.keys.get('YOUTUBE_API_KEY') or '',
        )
        field(adv, 'GROQ_API_KEY', 'Chave Groq', secret=True, initial=self.keys.get('GROQ_API_KEY') or '')

        def heading(parent, title, detail=None):
            ttk.Label(parent, text=title, style='Section.TLabel').pack(anchor='w', pady=(12, 4))
            if detail:
                ttk.Label(parent, text=detail, style='Sub.TLabel', wraplength=570).pack(
                    anchor='w', pady=(0, 5)
                )

        def model_picker(key, title):
            heading(ai, title)
            choices = {label: mid for mid, (label, _) in MODELS.items()}
            current = self.settings[key]
            if current not in MODELS:
                choices['Personalizado: ' + current] = current
            display = tk.StringVar(value=next(label for label, mid in choices.items() if mid == current))
            value = tk.StringVar(value=current)
            vals[key] = value
            cb = ttk.Combobox(ai, textvariable=display, values=list(choices), state='readonly')
            cb.pack(fill='x', pady=(3, 5))
            info = tk.StringVar()
            ttk.Label(ai, textvariable=info, wraplength=570, style='Sub.TLabel').pack(anchor='w')

            def update(*_):
                mid = choices[display.get()]
                value.set(mid)
                info.set(
                    MODELS.get(mid, ('', 'Modelo personalizado; precisa aceitar JSON Schema estrito.'))[1]
                )

            cb.bind('<<ComboboxSelected>>', update)
            update()
            ttk.Entry(ai, textvariable=value).pack(fill='x', pady=(3, 0))
            return cb

        transcript = tk.BooleanVar(value=self.settings['transcript_fallback'])
        vals['transcript_fallback'] = transcript
        ttk.Checkbutton(
            ai, text='Buscar na transcrição se a descrição não tiver ingredientes', variable=transcript
        ).pack(anchor='w', pady=5)
        heading(ai, '1. Extração', 'O primeiro modelo localiza os ingredientes na descrição original.')
        model_picker('model', 'Modelo principal')
        heading(
            ai,
            '2. Revisão',
            'O revisor recebe a descrição inteira e a seleção preliminar. Correções e dúvidas são sinalizadas.',
        )
        modevar = tk.StringVar(
            value='audit'
            if self.settings['cleanup_pass']
            else 'double'
            if self.settings['double_check']
            else 'single'
        )
        for key, label in [
            ('audit', 'Dois modelos: extração + auditoria (recomendado)'),
            ('double', 'Duas leituras independentes (modo anterior)'),
            ('single', 'Uma leitura, com validação de trechos'),
        ]:
            ttk.Radiobutton(ai, text=label, value=key, variable=modevar).pack(anchor='w', pady=3)
        auditbox = model_picker('cleanup_model', 'Modelo revisor')
        parallel = tk.BooleanVar(value=self.settings['parallel_checks'])
        vals['parallel_checks'] = parallel
        parallelbox = ttk.Checkbutton(
            ai, text='Leituras independentes em paralelo (modo anterior)', variable=parallel
        )
        parallelbox.pack(anchor='w', pady=4)

        def mode_changed(*_):
            auditbox.configure(state='readonly' if modevar.get() == 'audit' else 'disabled')
            parallelbox.configure(state='normal' if modevar.get() == 'double' else 'disabled')

        modevar.trace_add('write', mode_changed)
        mode_changed()
        heading(
            ai,
            '3. Lista final',
            'A lista fica em minúsculas. O programa embaralha linhas inteiras, preserva quantidades e sinaliza receitas com partes distintas.',
        )
        for key, label in [
            ('shuffle_ingredients', 'Embaralhar a ordem dos ingredientes'),
            ('portuguese_cleanup', 'Normalizar termos simples para português brasileiro'),
        ]:
            v = tk.BooleanVar(value=self.settings[key])
            vals[key] = v
            ttk.Checkbutton(ai, text=label, variable=v).pack(anchor='w', pady=4)
        heading(
            ai,
            '4. Velocidade',
            'As receitas continuam sendo processadas em paralelo. Cada auditoria espera apenas pela sua própria extração.',
        )
        effortvar = tk.StringVar(value=self.settings['effort'])
        vals['effort'] = effortvar
        for key, label in EFFORTS.items():
            ttk.Radiobutton(ai, text=label, value=key, variable=effortvar).pack(anchor='w', pady=2)
        workers = tk.IntVar(value=self.settings['workers'])
        vals['workers'] = workers
        wr = ttk.Frame(ai)
        wr.pack(fill='x', pady=(10, 0))
        ttk.Label(wr, text='Receitas simultâneas (1–6):').pack(side='left')
        ttk.Combobox(wr, values=[1, 2, 3, 4, 5, 6], textvariable=workers, width=5, state='readonly').pack(
            side='left', padx=8
        )
        ttk.Label(
            ai,
            text='Se houver limites da API, reduza o número de receitas simultâneas. As pausas da Groq são separadas por modelo.',
            wraplength=570,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=5)
        heading(access, 'Tema', 'Escolha o visual mais confortável para você.')
        theme = tk.StringVar(value=self.settings.get('theme', 'light'))
        vals['theme'] = theme
        for key, label in [('light', 'Claro — creme e rosa'), ('dark', 'Escuro — ameixa e rosa')]:
            ttk.Radiobutton(access, text=label, value=key, variable=theme).pack(anchor='w', pady=4)
        ttk.Label(access, text='Tamanho do texto', style='Section.TLabel').pack(anchor='w')
        fontvar = tk.IntVar(value=self.settings['font_size'])
        vals['font_size'] = fontvar
        ttk.Combobox(
            access, values=[10, 11, 12, 13, 14, 15, 16], textvariable=fontvar, state='readonly', width=8
        ).pack(anchor='w', pady=8)
        previewfont = tkfont.Font(root=w, family='Segoe UI', size=fontvar.get())
        ttk.Label(
            access, text='Exemplo: 2 xícaras de farinha de trigo', font=previewfont, wraplength=550
        ).pack(anchor='w', pady=8)
        fontvar.trace_add('write', lambda *_: previewfont.configure(size=fontvar.get()))
        for key, label in [
            ('high_contrast', 'Alto contraste'),
            ('reduce_motion', 'Reduzir movimento (sem animação de atividade)'),
        ]:
            v = tk.BooleanVar(value=self.settings[key])
            vals[key] = v
            ttk.Checkbutton(access, text=label, variable=v).pack(anchor='w', pady=7)
        ttk.Label(
            access,
            text='Os ajustes são aplicados ao salvar. Use F1 para abrir o guia, Tab para navegar e Enter para ativar os controles.',
            wraplength=600,
            style='Sub.TLabel',
        ).pack(anchor='w', pady=8)
        subtabs = ttk.Notebook(adv)
        subtabs.pack(fill='both', expand=True)
        p = ttk.Frame(subtabs)
        t = ttk.Frame(subtabs)
        subtabs.add(p, text='Prompt')
        subtabs.add(t, text='Modelo do documento')
        auditpage = ttk.Frame(subtabs)
        subtabs.add(auditpage, text='Prompt do revisor')
        audittext = self.textbox(auditpage)
        from .audit import AUDIT_PROMPT

        audittext.insert('1.0', AUDIT_PROMPT)
        audittext.configure(state='disabled')
        prompt = self.textbox(p)
        prompt.insert('1.0', self.settings['prompt'])
        template = self.textbox(t)
        template.insert('1.0', self.settings['template'])
        ttk.Label(
            adv,
            text='Use $Author$ para o nome editorial (Rotina), $SocialText$ para a divulgação e $SocialHandle$ para o perfil (Documentos).',
            style='Sub.TLabel',
            wraplength=580,
        ).pack(anchor='w', pady=3)

        def restore():
            prompt.delete('1.0', 'end')
            prompt.insert('1.0', PROMPT)
            template.delete('1.0', 'end')
            template.insert('1.0', TEMPLATE)

        ttk.Button(adv, text='Restaurar prompt e modelo originais desta versão', command=restore).pack(
            anchor='w', pady=3
        )

        def save():
            settings = dict(self.settings)
            settings.update({k: v.get() for k, v in vals.items() if k in settings})
            settings.update(
                prompt=prompt.get('1.0', 'end-1c'),
                template=template.get('1.0', 'end-1c'),
                cleanup_pass=modevar.get() == 'audit',
                double_check=modevar.get() == 'double',
            )
            if (
                '\n' in settings['author']
                or not settings['output'].strip()
                or not settings['model'].strip()
                or (settings['cleanup_pass'] and not settings['cleanup_model'].strip())
                or not settings['prompt'].strip()
                or '$IngredientsList$' not in settings['template']
            ):
                messagebox.showwarning(
                    'Configuração inválida',
                    'Confira autoria, pasta, modelo, prompt e marcador $IngredientsList$.',
                    parent=w,
                )
                return
            keys = {k: vals[k].get().strip() for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')}
            try:
                save_configuration(self, settings, keys)
                w.destroy()
                self.style()
                self.update_mode()
                self.adjust_access_size()
            except SetupError as exc:
                messagebox.showwarning('Configuração inválida', str(exc), parent=w)
            except OSError as exc:
                diagnostic(self.home, exc, 'configurações')
                messagebox.showerror(
                    'Erro',
                    'Não foi possível salvar todos os ajustes. Confira o espaço e as permissões; tente salvar novamente.',
                    parent=w,
                )

        ttk.Button(buttons, text='Salvar configurações', style='Primary.TButton', command=save).pack(
            side='right', pady=(10, 0)
        )
        ttk.Button(buttons, text='Cancelar', command=w.destroy).pack(side='right', padx=6, pady=(10, 0))


def main():
    try:
        with InstanceLock(APP_HOME / 'app.lock'):
            run_desktop()
    except AlreadyRunning:
        root = tk.Tk()
        root.withdraw()
        try:
            messagebox.showinfo(
                'Esquematizador de Receitas',
                'O aplicativo já está aberto. Use a janela existente para evitar conflitos no histórico.',
                parent=root,
            )
        finally:
            root.destroy()


def run_desktop():
    if sys.platform == 'win32':
        try:
            import ctypes
            from .windows import APP_ID

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    try:
        first = not any(
            (APP_HOME / name).exists()
            for name in ('config.json', 'settings.json', 'days', 'drafts', 'keys.env', 'onboarding.json')
        )
        app = App(root)
        app.offer_onboarding(first)
        if not first:
            # After an update from an older version, ask once for the details that are no longer built in.
            if app.migrated and not (
                app.settings['author'].strip() and app.settings['social_handle'].strip()
            ):
                root.after(300, lambda: app.onboarding(start=1))
            else:
                root.after_idle(app.offer_startup_clear)
    except Exception:
        root.destroy()
        raise

    def callback_error(exc_type, exc, tb):
        diagnostic(APP_HOME, exc, 'interface')
        messagebox.showerror(
            'Erro inesperado',
            'Não foi possível concluir a ação. Tente novamente. Se persistir, abra Mais opções → Abrir pasta de dados e logs e envie o arquivo runtime.log para quem cuida do aplicativo.',
        )

    root.report_callback_exception = callback_error
    root.mainloop()
