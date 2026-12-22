"""The recipe list and the review panel, and what is visible right now (wide or compact window)."""

import tkinter as tk
from datetime import date
from tkinter import ttk
from types import SimpleNamespace
from typing import Any

from receitas.domain import seasons
from receitas.domain.review import card_state
from receitas.ui.cards import RecipeList
from receitas.ui.guide import topic
from receitas.ui.helptip import HelpTip
from receitas.ui.layout.dates import friendly_date
from receitas.ui.redraw import batched
from receitas.ui.state import AppBase, window
from receitas.ui.steady import on_width

#: Below this window height (at 100 % and the usual text size; taller for larger text), the review
#: panel's spacing tightens and "Abrir vídeo" moves beside the recipe's name (a 1366×768 laptop).
TIGHT_ROOM = 780
#: Below this one, the recipe being reviewed also takes the whole width: the ingredients box keeps
#: its room at 1024×768 and with larger text.
FULL_WIDTH_ROOM = 690


class ContentMixin(AppBase):
    """The recipe list and the review panel, and what is visible right now (wide or compact window)."""

    def _build_content(self, parent: tk.Misc) -> None:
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
        self.list_tip = HelpTip(
            window(self),
            head,
            'Cada receita ganha uma etiqueta: verde quando está pronta, amarela quando vale dar uma '
            'olhadinha e rosa quando precisa de você. Clique numa receita para conferir.',
            title='As etiquetas coloridas',
            topic=topic('Entenda as etiquetas'),
        ).pack(side='left', padx=(px(4), 0))
        self.clearbtn = ttk.Button(
            head, text='Limpar lista', style='Ghost.TButton', compound='left', command=self.clear_list
        )
        self.clearbtn.pack(side='right')
        self.recipes = RecipeList(left, window(self), self.select_row, self.open_selected_document)
        self.recipes.pack(fill='both', expand=True)

        panel = self.card(content, 'Card.TFrame')
        self.review_panel = panel
        # Packed first so the main action stays visible even when the window is short.
        bar = self.review_bar = ttk.Frame(panel, style='Surface.TFrame')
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
        self.printbtn = ttk.Button(
            bar, text='Imprimir', style='CardGhost.TButton', compound='left', command=self.print_document
        )
        top = self.review_top = ttk.Frame(panel, style='Surface.TFrame')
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
        meta = self.review_meta = ttk.Frame(panel, style='Surface.TFrame')
        meta.pack(fill='x', pady=(px(6), 0))
        self.channel = tk.StringVar()
        ttk.Label(meta, textvariable=self.channel, style='CardSub.TLabel').pack(side='left')
        # A child of the panel (shown in the channel's row, or beside the name when space is tight).
        self.videobtn = ttk.Button(
            panel, text='Abrir vídeo', style='CardGhost.TButton', compound='left', command=self.video
        )
        self.videobtn.pack(in_=meta, side='right')
        self.notebox = self.card(panel, 'Look.TFrame')
        self.notebox.pack(fill='x', pady=(px(10), px(12)))
        self.note_icon = ttk.Label(self.notebox, style='Look.TLabel')
        self.note_icon.pack(side='left', anchor='n', padx=(0, px(10)))
        self.note = tk.StringVar()
        self.note_label = ttk.Label(self.notebox, textvariable=self.note, style='Look.TLabel', justify='left')
        self.note_label.pack(side='left', fill='x', expand=True)
        on_width(self.notebox, lambda width: self.fit_note(width))
        # And never wider than the room the note really got (fonts differ from computer to computer).
        self.note_label.bind('<Configure>', self.note_room, add='+')
        self.detailsbtn = ttk.Button(
            self.notebox, text='Entender o problema', style='Look.TButton', command=self.show_note
        )
        self.build_resend_button(self.notebox)  # "Tentar enviar novamente" after a failed upload
        # No list found: what she can do right here (shown under the note only then).
        self.recovery = ttk.Frame(panel, style='Surface.TFrame')
        self.listen_again_btn = ttk.Button(
            self.recovery, text='Tentar ouvir de novo', style='Card.TButton', command=self.listen_again
        )
        self.listen_again_btn.pack(side='left')
        ttk.Button(
            self.recovery, text='Abrir vídeo no YouTube', style='Card.TButton', command=lambda: self.video()
        ).pack(side='left', padx=(px(8), 0))
        ttk.Button(
            self.recovery,
            text='Digitar ou colar ingredientes',
            style='CardPrimary.TButton',
            command=self.type_ingredients,
        ).pack(side='left', padx=(px(8), 0))
        self.build_earlier_box(panel)  # "Você já fez esta receita", shown under the note when needed
        compare = ttk.Frame(panel, style='Surface.TFrame')
        compare.pack(fill='both', expand=True)
        compare.columnconfigure((0, 1), weight=1, uniform='compare')
        compare.rowconfigure(1, weight=1)
        self.source_title = tk.StringVar(value='Descrição do vídeo')
        ttk.Label(compare, textvariable=self.source_title, style='CardSmall.TLabel').grid(
            row=0, column=0, sticky='w', pady=(0, px(4))
        )
        ingredients_head = ttk.Frame(compare, style='Surface.TFrame')
        ingredients_head.grid(row=0, column=1, sticky='w', padx=(px(12), 0), pady=(0, px(4)))
        ttk.Label(ingredients_head, text='Ingredientes (pode corrigir)', style='CardSmall.TLabel').pack(
            side='left'
        )
        HelpTip(
            window(self),
            ingredients_head,
            'Um ingrediente por linha. As linhas pintadas de verde, à esquerda, mostram de onde veio cada '
            'um. Corrigiu? Ctrl+S guarda, e "Conferi e aprovo" leva para a próxima.',
            title='Conferindo a lista',
            topic=topic('Confira lado a lado'),
            on_card=True,
        ).pack(side='left', padx=(px(2), 0))
        left_box = ttk.Frame(compare, style='Surface.TFrame')
        left_box.grid(row=1, column=0, sticky='nsew')
        right_box = ttk.Frame(compare, style='Surface.TFrame')
        right_box.grid(row=1, column=1, sticky='nsew', padx=(px(12), 0))
        self.source = self.textbox(left_box, readonly=True)
        self.source.configure(state='disabled')
        self.ingredients = self.textbox(right_box)
        self.ingredients.bind('<<Modified>>', self.on_edit)

    # --- what is visible right now -------------------------------------------
    def update_view(self) -> None:
        px = self.px
        has_rows = bool(self.rows)
        if self.iso == date.today().isoformat():
            self._text(self.header_title, 'Receitas de hoje')
            self.todaybtn.pack_forget()
        else:
            self._text(self.header_title, 'Receitas do dia')
            if not self.todaybtn.winfo_manager():
                self.todaybtn.pack(side='left', padx=(px(4), 0))
        self.dayvar.set(friendly_date(self.iso))
        # Greeting from the real date and clock, never from the day being viewed.
        hello = self.greeting_shown = seasons.greeting(seasons.display_name(self.settings))
        self._text(self.compose_title, f'{hello} Cole aqui o e-mail com os links das receitas ♡')
        self.arrange_compose(compact=has_rows)
        # The paste card steps aside while a batch runs (the progress card takes its place) and,
        # on small windows, while a recipe is being reviewed.
        reviewing_small = bool(self.compact_layout) and has_rows and self.current is not None
        self._show(self.compose, not reviewing_small and not self.busy)
        self._text(
            self.placeholder,
            'Tem mais links? Cole aqui (Ctrl+V)…' if has_rows else 'Clique aqui e aperte Ctrl+V para colar…',
        )
        # Cards always stack above the recipe area, which takes whatever space is left.
        gap = px(6) if getattr(self, 'tight_review', False) else px(18)
        self._show(self.content, has_rows, fill='both', expand=True, pady=(gap, 0))
        # The three welcome steps only when they fit whole (never a sliver of icons at the bottom).
        welcome = (
            not has_rows
            and not self.busy
            and not getattr(self, 'clip_offer', None)
            and not getattr(self, 'short_window', False)
        )
        if welcome:
            for mark, icon in self.welcome_icons:
                image = self.icon(icon, 26, self.colors['accent'])
                if str(mark.cget('image')) != str(image):
                    mark.configure(image=image)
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
        # On a short, small window, while a recipe is open: the summary steps aside (like the paste
        # card; it comes back with "Lista") and the progress card keeps one slim line with "Pausar",
        # so the recipe keeps room for its buttons and its list.
        crowded = reviewing_small and bool(getattr(self, 'tight_review', False))
        self.slim_progress(crowded)
        self._show(self.progress_card, self.busy, pady=(px(14), 0), before=below)
        self._show(
            self.summary_card,
            bool(getattr(self, 'summary', None)) and not self.busy and not crowded,
            pady=(px(14), 0),
            before=below,
        )
        compact = bool(self.compact_layout)
        panel = has_rows and self.current is not None
        if compact:
            if panel:
                self.list_panel.grid_remove()
                self._grid(self.review_panel, row=0, column=0, columnspan=2, sticky='nsew')
                if not self.backbtn.winfo_manager():
                    self.backbtn.pack(side='left', before=self.nameentry, padx=(0, px(6)))
                self.closepanel.pack_forget()
            else:
                self.review_panel.grid_remove()
                self._grid(self.list_panel, row=0, column=0, columnspan=2, sticky='nsew')
            row = self.get() if panel else None
            if row is not None:  # a search began or ended: its row of buttons may step aside or return
                self.update_recovery(row, card_state(row).kind)
        else:
            self.backbtn.pack_forget()
            if not self.closepanel.winfo_manager():
                self.closepanel.pack(side='right')
            self._grid(self.list_panel, row=0, column=0, columnspan=1 if panel else 2, sticky='nsew')
            if panel:
                self._grid(self.review_panel, row=0, column=1, sticky='nsew', padx=(px(18), 0))
            else:
                self.review_panel.grid_remove()
        self.update_placeholder()

    def slim_progress(self, slim: bool) -> None:
        """The progress card with or without its bar and roomy padding."""
        if slim == getattr(self, 'progress_slim', False):
            return
        self.progress_slim = slim
        px = self.px
        self.progress_card.configure(padding=(px(16), px(8)) if slim else self.progress_padding)
        if slim:
            self.progress.pack_forget()
        else:
            self.progress.pack(fill='x', pady=(px(14), 0))

    @staticmethod
    def _text(widget: Any, text: str) -> None:
        """Change a label's words only when they differ (an unchanged text costs no redraw)."""
        if str(widget.cget('text')) != text:
            widget.configure(text=text)

    @staticmethod
    def _grid(widget: Any, **options: Any) -> None:
        """Place a panel in the grid unless it is already there exactly so.

        Placing it again, even in the same spot, makes Tk lay the whole window out once more; on
        Windows that showed as a flicker every time a recipe was clicked.
        """
        info = widget.grid_info() if widget.winfo_manager() == 'grid' else {}
        if info:
            padx = options.get('padx', 0)
            wanted = {
                'row': options['row'],
                'column': options['column'],
                'columnspan': options.get('columnspan', 1),
                'sticky': ''.join(sorted(options.get('sticky', ''))),
                'padx': padx if isinstance(padx, tuple) else (padx, padx),
            }
            current = {
                'row': int(info.get('row', -1)),
                'column': int(info.get('column', -1)),
                'columnspan': int(info.get('columnspan', 1)),
                'sticky': ''.join(sorted(str(info.get('sticky', '')))),
                'padx': _pair(info.get('padx', 0)),
            }
            if current == wanted:
                return
        widget.grid(**options)

    def _show(self, widget: Any, visible: bool, **pack: Any) -> bool:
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

    def back_to_list(self) -> None:
        if not self.check_edits():
            return
        self.recipes.selection_clear()
        with batched(self.content):  # one repaint on Windows
            self.load_editor(None)
            self.update_view()

    def fit_note(self, width: int | None = None) -> None:
        """Wrap the recipe's note beside its buttons, measured (never a guess): at large text sizes
        "Entender o problema" is wider, and the note gives it the room instead of cutting it."""
        px = self.px
        try:
            width = width if width is not None else self.notebox.winfo_width()
        except tk.TclError:
            return
        if width <= 1:
            return
        beside = [
            b
            for b in (self.detailsbtn, getattr(self, 'resendbtn', None))
            if b is not None and b.winfo_manager()
        ]
        taken = self.note_icon.winfo_reqwidth() + px(10) + sum(b.winfo_reqwidth() + px(8) for b in beside)
        wrap = max(px(160), width - taken - px(32))  # the card's own padding on both sides
        if abs(int(str(self.note_label.cget('wraplength') or 0)) - wrap) > 2:
            self.note_label.configure(wraplength=wrap)

    def note_room(self, event: tk.Event) -> None:
        """The note got less room than its wrap length (wider letters here): wrap to that room."""
        room = event.width - self.px(4)
        try:
            if room > self.px(80) and int(str(self.note_label.cget('wraplength') or 0)) > room:
                self.note_label.configure(wraplength=room)
        except tk.TclError:
            pass

    def text_room(self) -> float:
        """How much taller than usual the text is (1.0 at the usual size, 1.33 at 16)."""
        try:
            return max(1.0, int(self.settings.get('font_size', 12)) / 12)
        except (TypeError, ValueError):
            return 1.0

    def refit_layout(self) -> None:
        """The text size changed: decide the layout again for the window as it is."""
        try:
            width, height = self.root.winfo_width(), self.root.winfo_height()
        except tk.TclError:
            return
        if width > 1 and height > 1:
            self.fit_size(width, height)

    def adapt_layout(self, event: tk.Event) -> None:
        if event.widget is not self.root:
            return
        self.fit_size(event.width, event.height)

    def tighten_review(self, tight: bool) -> None:
        """Short window for the text size: "Abrir vídeo" moves up beside the recipe's name (the
        channel's row steps aside; the card in the list still shows the channel) and the spacing
        tightens, so the ingredients box keeps its room."""
        px = self.px
        self.notebox.pack_configure(pady=(px(4), px(6)) if tight else (px(10), px(12)))
        self.review_bar.pack_configure(pady=(px(6), 0) if tight else (px(14), 0))
        if tight:
            self.review_meta.pack_forget()
            self.videobtn.pack(in_=self.review_top, side='right', before=self.nameentry, padx=(px(8), 0))
        else:
            self.review_meta.pack(fill='x', pady=(px(6), 0), after=self.review_top)
            self.videobtn.pack(in_=self.review_meta, side='right', padx=0)
        if self.content.winfo_manager():
            self.content.pack_configure(pady=(px(6) if tight else px(18), 0))

    def fit_size(self, width: int, height: int) -> None:
        """The layout for a window this size. On a short window with larger text, the recipe being
        reviewed takes the whole width and the spacing around it tightens, so the ingredients box
        always keeps comfortable room (1024×768 and 1366×768 at any text size)."""
        event = SimpleNamespace(width=width, height=height)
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
            if hasattr(self, 'welcome'):
                self.update_view()
        roomy = event.height >= self.px(TIGHT_ROOM) * self.text_room()
        if getattr(self, 'tight_review', None) is None or self.tight_review == roomy:
            first = getattr(self, 'tight_review', None) is None
            self.tight_review = not roomy
            self.tighten_review(not roomy)
            if not first:
                self.update_view()  # the summary may step aside or come back
        tall = event.height >= self.px(FULL_WIDTH_ROOM) * self.text_room()
        compact = event.width < self.px(1040) or not tall
        if compact == self.compact_layout:
            return
        self.compact_layout = compact
        self.update_view()


def _pair(value: object) -> tuple[int, int]:
    """Tk reports padding as ``5`` or ``(0, 18)``; always a pair of whole numbers."""
    if isinstance(value, (tuple, list)):
        items = [int(str(v)) for v in value]
    else:
        items = [int(v) for v in str(value).split()] or [0]
    return (items[0], items[-1])
