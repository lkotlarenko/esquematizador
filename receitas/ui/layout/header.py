"""The header: the day, the greeting, Configurações, Como usar, the "⋯" menu, the seasonal band."""

import tkinter as tk
from tkinter import ttk

from receitas.domain import seasons
from receitas.ui.layout.dates import friendly_date

MENU_ITEMS = [
    ('next', 'Ir para a próxima que precisa de você'),
    ('approveall', 'Aprovar todas as prontas…'),
    ('repeats', 'Receitas que você já fez…'),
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
    ('resend', 'Tentar enviar de novo ao Google Drive'),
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


class HeaderMixin:
    """The header: the day, the greeting, Configurações, Como usar, the "⋯" menu, the seasonal band."""

    def menu_command(self, key):
        commands = {
            'next': self.next_review,
            'approveall': self.approve_ready,
            'repeats': self.choose_repeats,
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
            'resend': self.reupload,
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
