"""The header: the day, the greeting, Configurações, Como usar, the "⋯" menu, the seasonal band."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from receitas.domain import seasons
from receitas.ui.layout.dates import friendly_date
from receitas.ui.menu_panel import MenuPanel
from receitas.ui.state import AppBase, window

# The ⋯ Mais opções panel: one column per group, a small heading on each (see ui/menu_panel.py).
MENU_GROUPS = [
    (
        'Esta receita',
        [
            ('note', 'Entender esta receita'),
            ('original', 'Ver a descrição completa do vídeo'),
            ('copy', 'Copiar os ingredientes'),
            ('save', 'Salvar alterações da receita'),
            ('preview', 'Ver prévia do documento'),
            ('single', 'Criar só o documento desta receita'),
            ('pdf', 'Salvar esta receita em PDF'),
            ('print', 'Imprimir esta receita'),
            ('retry', 'Buscar esta receita de novo'),
            ('remote', 'Já atualizei a cópia no Google Drive'),
            ('remove', 'Tirar esta receita da lista'),
        ],
    ),
    (
        'A lista do dia',
        [
            ('next', 'Ir para a próxima que precisa de você'),
            ('approveall', 'Aprovar todas as prontas…'),
            ('repeats', 'Receitas que você já fez…'),
            ('retryfailed', 'Tentar de novo as que deram erro'),
            ('add', 'Adicionar links sem buscar'),
            ('restore', 'Trazer de volta a lista apagada'),
            ('historysave', 'Salvar o histórico agora'),
        ],
    ),
    (
        'Documentos e Google Drive',
        [
            ('folder', 'Abrir pasta das receitas'),
            ('sync', 'Enviar documentos ao Google Drive'),
            ('resend', 'Tentar enviar de novo ao Google Drive'),
        ],
    ),
    (
        'Dias e receitas',
        [
            ('search', 'Procurar receitas…  (Ctrl+F)'),
            ('stats', 'Estatísticas'),
            ('today', 'Voltar para hoje'),
            ('date', 'Escolher outro dia…'),
        ],
    ),
    (
        'Ajuda',
        [
            ('updates', 'Procurar atualizações'),
            ('help', 'Como usar'),
            ('data', 'Abrir a pasta de dados (para pedir ajuda)'),
            ('about', 'Sobre o Esquematizador'),
        ],
    ),
]
# Groups that share a column (so the panel stays short on small screens).
MENU_COLUMNS = [
    ['Esta receita'],
    ['A lista do dia', 'Documentos e Google Drive'],
    ['Dias e receitas', 'Ajuda'],
]
MENU_ITEMS = [item for _, items in MENU_GROUPS for item in items]


BAND_ROOM = 620  # below this window height (at 100 %), the special weeks' band steps aside


class HeaderMixin(AppBase):
    """The header: the day, the greeting, Configurações, Como usar, the "⋯" menu, the seasonal band."""

    def menu_command(self, key: str) -> Callable[[], object]:
        commands: dict[str, Callable[[], object]] = {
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
    def _build_header(self, main: tk.Misc) -> None:
        px = self.px
        h = ttk.Frame(main)
        self.header = h
        h.pack(fill='x', pady=(0, px(16)))
        self.header_logo = ttk.Label(h, image=self.app_logo(42)) if self.icon_data else None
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
            style='Down.Day.TButton',
            compound='left',
            command=self.calendar_window,
        )
        self.daylabel.pack(side='left')
        self.todaybtn = ttk.Button(dates, text='Voltar para hoje', style='Link.TButton', command=self.today)
        self.more = ttk.Button(h, text='Mais opções', style='Down.Ghost.TButton', compound='left')
        self.more.pack(side='right')
        self.menu = MenuPanel(window(self), self.more)
        self.more.configure(command=self.menu.toggle)
        self.settings_btn = ttk.Button(
            h, text='Configurações', style='Ghost.TButton', compound='left', command=self.settings_window
        )
        self.settings_btn.pack(side='right', padx=(px(4), 0))
        self.helpbtn = ttk.Button(
            h, text='Como usar', style='Ghost.TButton', compound='left', command=self.help
        )
        self.helpbtn.pack(side='right')
        h.bind('<Configure>', lambda e: self.fit_header() if e.widget is h else None, add='+')

    def fit_header(self) -> None:
        """With large text on a small screen the three buttons on the right show only their icons,
        instead of the last one being cut in half ("Como usa"). The words come back when they fit."""
        h = getattr(self, 'header', None)
        if h is None or not h.winfo_exists():
            return
        px = self.px
        buttons = (self.helpbtn, self.settings_btn, self.more)
        font = self.bodyfont
        shown = str(self.helpbtn.cget('compound')) != 'image'
        # What the buttons need with their words. While the words are shown that is measured, and
        # remembered for this text size; while only the icons are, the remembered width is used
        # (an estimate only before it was ever measured). A guess on one side and a measure on the
        # other could disagree and make the buttons flip back and forth.
        need = sum(b.winfo_reqwidth() for b in buttons)
        measured: dict[tuple[int, int], int] = self.__dict__.setdefault('_header_words', {})
        key = (int(font.actual('size')), px(100))
        if shown:
            measured[key] = need
            words = need
        else:
            words = measured.get(key) or need + sum(
                font.measure(str(b.cget('text'))) + px(8) for b in buttons
            )
        left = sum(
            w.winfo_reqwidth() + px(12)
            for w in h.pack_slaves()
            if w not in buttons and w.pack_info().get('side') == 'left'
        )
        room = h.winfo_width() - left - px(16)
        fits = room >= words + (0 if shown else px(12))  # a little more room before the words return
        if fits == shown:
            return
        for b in buttons:
            b.configure(compound='left' if fits else 'image')
        self.more.configure(style='Down.Ghost.TButton' if fits else 'Ghost.TButton')

    def show_season(self) -> None:
        """Show the special week's band (or hide it), following the real date."""
        band = getattr(self, 'season_band', None)
        if band is None:
            return
        season = getattr(self, 'active_season', None)
        if season and not self.too_short_for_band():
            if not band.winfo_manager():
                band.pack(side='top', fill='x', before=self.mainframe)
        elif band.winfo_manager():
            band.pack_forget()
        band.set_season(season)
        if not band.winfo_manager():
            band.stop()  # stepped aside (or no special week): no timer left running

    def too_short_for_band(self, height: int | None = None) -> bool:
        """On a short window the recipes need every line: the decorative band steps aside."""
        try:
            height = height if height is not None else self.root.winfo_height()
        except tk.TclError:
            return False
        try:
            taller = max(1.0, int(self.settings.get('font_size', 12)) / 12)  # larger text needs more room
        except (TypeError, ValueError):
            taller = 1.0
        return 1 < height < self.px(BAND_ROOM) * taller

    def fit_band(self, event: tk.Event) -> None:
        """Follow the window's height (the band comes back when there is room again)."""
        band = getattr(self, 'season_band', None)
        if event.widget is not self.root or band is None or not getattr(self, 'active_season', None):
            return
        if self.too_short_for_band(event.height) == bool(band.winfo_manager()):
            self.show_season()

    def watch_season(self) -> None:
        """The app may stay open across midnight into (or out of) a special week, or onto the very day."""
        if getattr(self, 'closed', False):
            return
        if seasons.season() != getattr(self, 'season_day_key', None):
            self.season_day_key = seasons.season()
            self.style()
        if seasons.greeting(seasons.display_name(self.settings)) != getattr(self, 'greeting_shown', None):
            self.update_view()  # "Bom dia" became "Boa tarde", or a new day began
        self.root.after(15 * 60 * 1000, self.watch_season)
