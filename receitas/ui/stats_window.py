"""Estatísticas: how many recipes, from where, the time saved, favourite channels and dishes.

Everything is computed from the history on this computer; nothing is sent anywhere.
"""

import copy
import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import ttk

from receitas.domain import stats
from receitas.domain.text import plural, word
from receitas.storage.search import all_days
from receitas.ui import present, window_size
from receitas.ui.background import run_in_background
from receitas.ui.charts import RankedBars, SplitBar
from receitas.ui.guide import topic
from receitas.ui.helptip import HelpTip
from receitas.ui.redraw import batched
from receitas.ui.scrolling import ScrollFrame
from receitas.ui.state import AppBase, Row, window
from receitas.ui.textfit import wrap_with

HOW_WE_COUNT = (
    'Para cada receita, contamos o que levaria para abrir o vídeo, ler ou ouvir '
    'os ingredientes, digitá-los e montar o documento no Word. Depois descontamos o tempo que o programa '
    'levou e o tempo da sua conferência. É uma conta feita para menos, nunca para mais.'
)


def average(value: float) -> str:
    """ "2 receitas", "2,5 receitas", "1 receita"."""
    number = f'{value:.1f}'.replace('.', ',').removesuffix(',0')
    return f'{number} receita' + ('' if number == '1' else 's')


class StatsMixin(AppBase):
    """The Estatísticas window (loaded in the background); mixed into ``App``."""

    stats_period = 'month'
    stats_by = 'recipe'
    stats_dialog: tk.Toplevel  # exists once the window has been opened
    stats_data: dict[str, list[Row]] | None

    @staticmethod
    def load_stats_days(home: Path, iso: str | None, rows: list[Row]) -> dict[str, list[Row]]:
        """Read all history files (runs in the background: years of history take a moment)."""
        days = all_days(home)
        if iso:
            days[iso] = rows
        return days

    def stats_window(self) -> None:
        if getattr(self, 'stats_dialog', None) and self.stats_dialog.winfo_exists():
            self.stats_dialog.lift()
            return
        px = self.px
        w = tk.Toplevel(self.root)
        self.stats_dialog = w
        present.prepare(window(self), w)  # out of sight until it is complete
        w.title('Estatísticas')
        w.transient(self.root)
        w.configure(bg=self.colors['bg'])
        width = min(px(840), w.winfo_screenwidth() - 40)
        height = min(px(700), w.winfo_screenheight() - 80)
        window_size.centre(w, self.root, width, height)
        w.minsize(min(px(520), width), min(px(400), height))
        outer = ttk.Frame(w, padding=self.space('xl'))
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='Estatísticas', style='Title.TLabel').pack(anchor='w')
        wrap_with(
            ttk.Label(
                outer,
                text='Um resumo das receitas que você organizou. Esses números ficam só neste computador.',
                style='Sub.TLabel',
                wraplength=px(600),
            ),
            outer,
            inset=2 * self.space('xl'),
        ).pack(anchor='w', fill='x', pady=(0, px(12)))
        periods = ttk.Frame(outer)
        periods.pack(fill='x', pady=(0, px(14)))
        self.stats_period_buttons: dict[str, ttk.Button] = {}
        for key, label in stats.PERIODS:
            b = ttk.Button(periods, text=label, command=partial(self.stats_choose, key))
            b.pack(side='left', padx=(0, px(6)))
            self.stats_period_buttons[key] = b
        by_row = ttk.Frame(outer)
        by_row.pack(fill='x', pady=(0, px(12)))
        ttk.Label(by_row, text='Contar pela:', style='Sub.TLabel').pack(side='left', padx=(0, px(8)))
        self.stats_by_buttons: dict[str, ttk.Button] = {}
        for key, label in stats.BY_CHOICES:
            b = ttk.Button(by_row, text=label, command=partial(self.stats_choose_by, key), width=0)
            b.pack(side='left', padx=(0, px(6)))
            self.stats_by_buttons[key] = b
        HelpTip(
            window(self),
            by_row,
            '"Data da receita" conta cada receita no dia da lista em que ela estava. "Data em que criei" '
            'conta no dia em que o documento foi criado de verdade, mesmo que fosse a receita de outro dia.',
            title='Qual data contar',
            topic=topic('Estatísticas'),
        ).pack(side='left', padx=(px(2), 0))
        bottom = ttk.Frame(outer)
        bottom.pack(side='bottom', fill='x', pady=(px(12), 0))
        ttk.Button(bottom, text='Fechar', style='Primary.TButton', command=w.destroy).pack(side='right')
        self.stats_scroll = ScrollFrame(outer, window(self))
        self.stats_scroll.pack(fill='both', expand=True)
        self.stats_body = self.stats_scroll.inner
        w.bind('<Escape>', lambda e: w.destroy())
        # History is read in the background; a calm "Carregando…" shows meanwhile.
        self.stats_data = None
        self.stats_render()
        rows = copy.deepcopy(list(getattr(self, 'rows', None) or []))
        run_in_background(
            window(self),
            lambda: self.load_stats_days(self.home, getattr(self, 'iso', None), rows),
            self.stats_loaded,
        )
        present.present(window(self), w)
        w.focus_set()

    def stats_loaded(self, days: dict[str, list[Row]] | None, error: BaseException | None) -> None:
        if error is not None:
            days = {}
        self.stats_data = days
        self._stats_redraw()

    def _stats_redraw(self) -> None:
        """Other numbers: every chart changes in one repaint on Windows."""
        dialog = getattr(self, 'stats_dialog', None)
        if dialog is not None and dialog.winfo_exists():
            with batched(dialog):
                self.stats_render()

    def stats_choose_by(self, by: str) -> None:
        """Contar pela data da receita (o dia escolhido no programa) ou pela data em que criei."""
        StatsMixin.stats_by = by
        self._stats_redraw()

    def stats_choose(self, period: str) -> None:
        StatsMixin.stats_period = period
        self._stats_redraw()

    def stats_render(self, animate: bool = True) -> None:
        if not (getattr(self, 'stats_dialog', None) and self.stats_dialog.winfo_exists()):
            return
        px, c = self.px, self.colors
        self.stats_dialog.configure(bg=c['bg'])
        self.stats_scroll.restyle()
        self.stats_scroll.canvas.yview_moveto(0)
        for key, b in self.stats_period_buttons.items():
            b.configure(style='Primary.TButton' if key == self.stats_period else 'Ghost.TButton')
        for key, b in getattr(self, 'stats_by_buttons', {}).items():
            b.configure(style='Primary.TButton' if key == self.stats_by else 'Ghost.TButton')
        for child in self.stats_body.winfo_children():
            child.destroy()
        if self.stats_data is None:
            ttk.Label(self.stats_body, text='Carregando os números…', style='Sub.TLabel').pack(
                anchor='w', pady=(px(20), 0)
            )
            return
        summary = stats.summarize(self.stats_data, self.stats_period, by=self.stats_by)
        self.stats_summary = summary
        if not summary['recipes']:
            self._stats_empty()
            return
        tiles = ttk.Frame(self.stats_body)
        tiles.pack(fill='x')
        for col in range(3):
            tiles.columnconfigure(col, weight=1, uniform='tile')
        n = summary['recipes']
        first = self._stats_tile(tiles, 0, 'Receitas organizadas', str(n))
        split = SplitBar(window(self), first)
        split.canvas.pack(fill='x', pady=(px(10), 0))
        split.set(
            [
                (
                    summary['description'],
                    plural(summary['description'], 'lida', 'lidas') + ' na descrição do vídeo',
                ),
                (summary['speech'], plural(summary['speech'], 'ouvindo', 'ouvindo') + ' o vídeo'),
            ]
        )
        saved = self._stats_tile(tiles, 1, 'Tempo economizado', stats.short_minutes(summary['saved_minutes']))
        self._tile_text(saved, 'Uma estimativa cuidadosa, para menos.').pack(anchor='w', pady=(px(6), 0))
        self.stats_how = ttk.Button(
            saved,
            text='Como calculamos?',
            style='CardLink.TButton',
            command=lambda: self.inform('Como calculamos o tempo', HOW_WE_COUNT, icon='clock'),
        )
        self.stats_how.pack(anchor='w', pady=(px(4), 0))
        days = self._stats_tile(tiles, 2, 'Dias com receitas', str(summary['days']))
        per_day = n / summary['days'] if summary['days'] else 0
        self._tile_text(days, f'Em média, {average(per_day)} por dia.').pack(anchor='w', pady=(px(6), 0))
        if summary.get('ahead'):
            k = summary['ahead']
            self._tile_text(
                days,
                f'{plural(k, "receita")} {word(k, "foi preparada", "foram preparadas")} antes do dia dela'
                + ('s.' if k != 1 else '.'),
            ).pack(anchor='w', pady=(px(4), 0))
        charts = ttk.Frame(self.stats_body)
        charts.pack(fill='both', expand=True, pady=(px(14), 0))
        charts.columnconfigure(0, weight=1, uniform='chart')
        charts.columnconfigure(1, weight=1, uniform='chart')
        self.stats_channels = self._stats_chart(
            charts,
            0,
            'Canais mais frequentes',
            summary['channels'][:6],
            'Nenhum canal ainda.',
            animate,
        )
        words = [(w.capitalize(), k) for w, k in summary['words'][:6]]
        self.stats_words = self._stats_chart(
            charts, 1, 'Palavras mais comuns nas receitas', words, 'Nenhuma palavra ainda.', animate
        )

    def _stats_tile(self, parent: tk.Misc, col: int, title: str, value: str) -> ttk.Frame:
        px = self.px
        card = self.card(parent, 'Card.TFrame')
        card.grid(row=0, column=col, sticky='nsew', padx=(0 if col == 0 else px(10), 0))
        self._tile_text(card, title, 'CardSub.TLabel').pack(anchor='w')
        ttk.Label(card, text=value, style='CardStat.TLabel').pack(anchor='w', pady=(px(2), 0))
        return card

    def _tile_text(self, card: ttk.Frame, text: str, style: str = 'CardSmall.TLabel') -> ttk.Label:
        """A line on a card that wraps to the card's width (never cut off at large text sizes)."""
        inset = 2 * self.space('lg') + self.px(4)  # the card's padding (Card.TFrame) on both sides
        return wrap_with(ttk.Label(card, text=text, style=style, wraplength=self.px(180)), card, inset=inset)

    def _stats_chart(
        self, parent: tk.Misc, col: int, title: str, items: list[tuple[str, int]], empty: str, animate: bool
    ) -> RankedBars | None:
        px = self.px
        card = self.card(parent, 'Card.TFrame')
        card.grid(row=0, column=col, sticky='nsew', padx=(0 if col == 0 else px(10), 0))
        self._tile_text(card, title, 'CardTitle.TLabel').pack(anchor='w', pady=(0, px(8)))
        if not items:
            self._tile_text(card, empty, 'CardSub.TLabel').pack(anchor='w')
            return None
        hint = tk.StringVar(master=card, value='Clique numa barra para ver essas receitas.')

        def hover(label: str | None, count: int) -> None:
            hint.set(
                f'{label}: {plural(count, "receita", "receitas")}. Clique para ver.'
                if label
                else 'Clique numa barra para ver essas receitas.'
            )

        chart = RankedBars(window(self), card, on_click=self.stats_open_search, on_hover=hover)
        chart.canvas.pack(fill='x')
        hint_label = self._tile_text(card, '')
        hint_label.configure(textvariable=hint)
        hint_label.pack(anchor='w', pady=(px(8), 0))
        chart.set(items, animate=animate)
        chart.hint = hint
        return chart

    def _stats_empty(self) -> None:
        px = self.px
        box = self.card(self.stats_body, 'Card.TFrame')
        box.configure(height=px(320))
        box.pack_propagate(False)
        box.pack(fill='x')
        inner = ttk.Frame(box, style='Surface.TFrame')
        inner.place(relx=0.5, rely=0.45, anchor='center')
        self.stats_empty_icon = self.icon('calendar', 40, self.colors['accent'])
        ttk.Label(inner, image=self.stats_empty_icon, style='Card.TLabel').pack()
        title = {
            'week': 'Nenhuma receita nesta semana ainda',
            'month': 'Nenhuma receita neste mês ainda',
            'year': 'Nenhuma receita neste ano ainda',
        }.get(self.stats_period, 'Ainda não há receitas por aqui')
        ttk.Label(inner, text=title, style='CardTitle.TLabel').pack(pady=(px(10), px(4)))
        ttk.Label(
            inner,
            text='Quando você buscar receitas, os números aparecem aqui sozinhos.',
            style='CardSub.TLabel',
            justify='center',
        ).pack()
        if self.stats_period != 'all' and stats.summarize(self.stats_data or {}, 'all')['recipes']:
            ttk.Button(
                inner,
                text='Ver todo o período',
                style='Card.TButton',
                command=lambda: self.stats_choose('all'),
            ).pack(pady=(px(14), 0))

    def stats_open_search(self, text: str) -> None:
        self.search_window()
        if getattr(self, 'search_dialog', None) and self.search_dialog.winfo_exists():
            self.search_query.set(text)
            self.search_dialog.lift()
