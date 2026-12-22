"""The template editor window: picker bar, parts list, Texto / Aparência tabs, preview."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk
from typing import Any

from receitas.documents.casing import CASES, close_tag, open_tag
from receitas.documents.templates import (
    ALIGNMENTS,
    FONTS,
    HIGHLIGHTS,
    KINDS,
    LISTS,
    SIZES,
    SPACING,
    STARTERS,
    WILDCARDS,
)
from receitas.ui import present, window_size
from receitas.ui.doc_preview import DocPreview
from receitas.ui.menu_panel import MenuPanel
from receitas.ui.modal import run_modal
from receitas.ui.redraw import batched
from receitas.ui.rowlist import RowList
from receitas.ui.scrolling import ScrollFrame
from receitas.ui.steady import SteadyText, fixed_width, on_width
from receitas.ui.templates.base import EditorBase
from receitas.ui.templates.swatches import ColorSwatches
from receitas.ui.templates.variables import VariablesWindow
from receitas.ui.textfit import fit_buttons, flow_with, worded_switch, wrap_with
from receitas.ui.theme import bind_shortcut


def outside_text(action: Callable[[], object]) -> Callable[[Any], object]:
    """A shortcut that does nothing inside a text box (there, Ctrl+Z undoes the typing instead)."""
    return lambda event: None if isinstance(event.widget, tk.Text) else action()


class EditorLayout(EditorBase):
    """Building and arranging the editor window."""

    # --- window ---------------------------------------------------------------------
    def build(self) -> None:
        app, px, c = self.app, self.app.px, self.app.colors
        w = self.window = tk.Toplevel(self.parent)
        present.prepare(self.app, w)  # invisible until it is complete (see editor.__init__)
        w.title('Modelos de documento')
        w.configure(bg=c['bg'])
        # Always fits the screen (1366×768 with 150 % text included); every part scrolls.
        width = min(px(1180), w.winfo_screenwidth() - 40)
        height = min(px(760), w.winfo_screenheight() - 80)
        window_size.centre(w, self.parent.winfo_toplevel(), width, height)
        w.minsize(min(px(720), width), min(px(460), height))
        # Not "transient": on Windows that would take away the maximise button. It opens at the size
        # and place she left it (maximised too), always inside the screen.
        w.resizable(True, True)
        window_size.apply(
            w,
            str(app.settings.get('template_editor_geometry', '')),
            min(px(720), width),
            min(px(460), height),
        )
        present.stage(w)  # at its real size already (maximised or not): everything is laid out once
        outer = ttk.Frame(w, padding=(app.space('lg'), app.space('md')))
        outer.pack(fill='both', expand=True)
        head = ttk.Frame(outer)
        head.pack(fill='x', pady=(0, px(10)))
        self.tutorial_button = ttk.Button(
            head, text='Como funciona?', style='Ghost.TButton', command=lambda: self.start_tutorial()
        )
        self.tutorial_button.pack(side='right', anchor='n')
        # A calm, always-visible answer to "did it save?".
        self.save_badge = ttk.Frame(head, style='Window.Ready.TFrame', padding=(px(12), px(5)))
        self.save_badge.pack(side='right', anchor='n', padx=(0, px(10)))
        self.save_text = tk.StringVar(master=w, value='Alterações salvas ✓')
        self.save_label = ttk.Label(self.save_badge, textvariable=self.save_text, style='Ready.TLabel')
        self.save_label.pack()
        titles = ttk.Frame(head)
        titles.pack(side='left', fill='x', expand=True)
        ttk.Label(titles, text='Modelos de documento', style='Title.TLabel').pack(anchor='w')
        self.head_note = ttk.Label(
            titles,
            text='Monte o jeito que as receitas ficam no Word. As mudanças são guardadas sozinhas.',
            style='Sub.TLabel',
            justify='left',
        )
        self.head_note.pack(anchor='w', fill='x')
        on_width(titles, lambda width: self.head_note.configure(wraplength=max(px(200), width)))
        # On short screens the subtitle steps aside so the parts list gets the room.
        w.bind('<Configure>', lambda e: self.fit_height(e) if e.widget is w else None, add='+')
        foot = ttk.Frame(outer)
        foot.pack(side='bottom', fill='x', pady=(px(10), 0))
        ttk.Button(foot, text='Fechar', style='Primary.TButton', command=self.close).pack(side='right')
        self.redo_button = ttk.Button(foot, text='Refazer', style='Ghost.TButton', command=self.redo)
        self.redo_button.pack(side='right', padx=(0, px(8)))
        self.undo_button = ttk.Button(foot, text='Desfazer', style='Ghost.TButton', command=self.undo)
        self.undo_button.pack(side='right')
        self.status = tk.StringVar(master=w)
        self.status_label = ttk.Label(foot, textvariable=self.status, style='Sub.TLabel', justify='left')
        self.status_label.pack(side='left', fill='x', expand=True)
        on_width(foot, lambda width: self.status_label.configure(wraplength=max(px(160), width - px(330))))
        body = ttk.Frame(outer)
        body.pack(fill='both', expand=True)
        self.body = body
        body.rowconfigure(1, weight=1)
        # The parts column grows a little with larger text, so its buttons keep their words whole.
        parts_width = int(px(300) * min(1.08, app.text_room()))
        body.columnconfigure(0, weight=0, minsize=parts_width)
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, weight=0)
        # Top: which template (one calm row).
        self.build_templates(body)
        # Left: the parts of the document (the column scrolls only if the screen is very short).
        self.left = ScrollFrame(body, app)
        self.left.grid(row=1, column=0, sticky='nsew', padx=(0, px(14)))
        self.left.canvas.configure(width=parts_width)
        self.build_sections(self.left.inner)
        # Right: tabs for the text, the look and the preview.
        self.tabs_card = app.card(body, 'Card.TFrame', padding=6)
        # Its share of the window never depends on its texts, which wrap to whatever it gets:
        # the two chased each other through some fifteen layouts each time the window opened maximised.
        fixed_width(self.tabs_card, px(360))
        self.tabs_card.grid(row=1, column=1, sticky='nsew')
        self.tabs = ttk.Notebook(self.tabs_card, style='Card.TNotebook')
        self.tabs.pack(fill='both', expand=True)
        pad = (px(16), px(12), px(16), px(16))
        self.text_page = ScrollFrame(self.tabs, app, 'Surface.TFrame', padding=pad)
        self.look_page = ScrollFrame(self.tabs, app, 'Surface.TFrame', padding=pad)
        self.preview_tab = ttk.Frame(self.tabs, style='Surface.TFrame', padding=px(12))
        self.tabs.add(self.text_page, text='  Texto  ')
        self.tabs.add(self.look_page, text='  Aparência  ')
        self.tabs.add(self.preview_tab, text='  Prévia  ')
        self.build_editor(self.text_page.inner, self.look_page.inner)
        self.tabs.bind('<<NotebookTabChanged>>', self.tab_changed, add='+')
        # The preview sits beside the tabs on wide windows, or in its own tab on narrow ones.
        self.preview_side = app.card(body, 'Card.TFrame')
        fixed_width(self.preview_side, px(320))  # its note wraps to its width too
        self.preview_box = ttk.Frame(body, style='Surface.TFrame')
        self.build_preview(self.preview_box)
        self.preview_box.lift()
        self.wide = None
        body.bind('<Configure>', self.arrange, add='+')
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', lambda e: self.close())
        for key, action in (('z', self.undo), ('y', self.redo), ('Z', self.redo)):
            # Inside the text box, Ctrl+Z undoes typing (the box's own undo) instead.
            bind_shortcut(w, key, outside_text(action), add='+')
        self.grab()

    def fit_height(self, event: Any) -> None:
        short = event.height < self.app.px(700)
        if short and self.head_note.winfo_manager():
            self.head_note.pack_forget()
        elif not short and not self.head_note.winfo_manager():
            self.head_note.pack(anchor='w', fill='x')

    def arrange(self, event: Any = None) -> None:
        """Wide window: preview beside the tabs. Narrow: preview in the "Prévia" tab."""
        px = self.app.px
        width = event.width if event is not None else self.body.winfo_width()
        wide = width >= px(1040)
        if wide == self.wide:
            return
        self.wide = wide
        self.preview_box.pack_forget()
        if wide:
            self.body.columnconfigure(1, weight=1, minsize=px(360))
            self.body.columnconfigure(2, weight=1, minsize=px(320))
            self.preview_side.grid(row=1, column=2, sticky='nsew', padx=(px(14), 0))
            self.preview_box.pack(in_=self.preview_side, fill='both', expand=True)
            if self.tabs.select() == str(self.preview_tab):
                self.tabs.select(self.text_page)
            self.tabs.tab(self.preview_tab, state='hidden')
        else:
            self.preview_side.grid_remove()
            self.body.columnconfigure(1, weight=1, minsize=0)
            self.body.columnconfigure(2, weight=0, minsize=0)
            self.tabs.tab(self.preview_tab, state='normal')
            self.preview_box.pack(in_=self.preview_tab, fill='both', expand=True)
        self.preview_box.lift()

    def restyle(self) -> None:
        """The computer switched between light and dark while the editor was open."""
        if not self.window.winfo_exists():
            return
        with batched(self.window):  # every colour changes: one repaint on Windows
            self.window.configure(bg=self.app.colors['bg'])
            for page in (self.left, self.text_page, self.look_page):
                page.restyle()
            self.section_list.restyle()
            self.apply_icons()
            if getattr(self, 'swatches', None) is not None:
                self.swatches.restyle()
            self.show_section()
        if getattr(self, 'tutorial', None) is not None:
            self.tutorial.restyle()

    def show_preview(self) -> None:
        """Make sure the preview is visible (switches to the Prévia tab on narrow windows)."""
        if not self.wide:
            self.tabs.select(self.preview_tab)

    def grab(self) -> None:
        try:
            self.window.grab_set()
        except tk.TclError:
            pass

    def build_templates(self, parent: Any) -> None:
        px = self.app.px
        bar = self.app.card(parent, 'Card.TFrame', padding=(14, 10))
        bar.grid(row=0, column=0, columnspan=3, sticky='ew', pady=(0, px(12)))
        self.templates_card = bar
        ttk.Label(bar, text='Modelo:', style='CardTitle.TLabel').pack(side='left', padx=(0, px(8)))
        self.template_var = tk.StringVar(master=self.window)
        self.template_picker = ttk.Combobox(
            bar, textvariable=self.template_var, state='readonly', height=12, width=24
        )
        self.template_picker.bind('<<ComboboxSelected>>', self.template_clicked, add='+')
        # The buttons are packed first so they keep their words whole; the picker gives way instead.
        self.more_button = ttk.Button(
            bar, text='Mais opções', style='Down.CardChip.TButton', command=lambda: self.more_menu.toggle()
        )
        self.more_button.pack(side='right')
        self.duplicate_button = ttk.Button(
            bar, text='Duplicar', style='CardChip.TButton', command=self.duplicate
        )
        self.duplicate_button.pack(side='right', padx=(px(6), px(6)))
        self.use_button = ttk.Button(
            bar, text='Usar este modelo', style='CardPrimary.TButton', command=self.use_template
        )
        self.use_button.pack(side='right', padx=(px(8), 0))
        self.template_picker.pack(side='left')
        self.in_use_note = ttk.Label(bar, style='CardSmall.TLabel')
        self.in_use_note.pack(side='left', padx=(px(10), px(6)))
        menu = self.more_menu = MenuPanel(self.app, self.more_button)
        menu.add_heading('Este modelo')
        self.own_actions = [  # not for the model that comes with the program
            menu.add_command(label='Renomear este modelo…', command=self.rename),
            menu.add_command(label='Excluir este modelo…', command=self.delete),
        ]
        menu.add_heading('Trocar modelos com alguém')
        menu.add_command(label='Enviar este modelo para alguém…', command=self.export_template)
        menu.add_command(label='Abrir um modelo recebido…', command=self.import_template)
        menu.add_separator()
        menu.add_heading('Começar de um modelo pronto')
        for key, (label, hint, _, _) in STARTERS.items():
            menu.add_command(label=f'{label}: {hint}', command=partial(self.new_from_starter, key))

    def build_sections(self, parent: Any) -> None:
        px = self.app.px
        card = self.app.card(parent, 'Card.TFrame')
        card.pack(fill='x')
        self.sections_card = card
        ttk.Label(card, text='Partes do documento', style='CardTitle.TLabel').pack(anchor='w')
        self.sections_hint = ttk.Label(
            card,
            text='Clique numa parte para mudar o texto ou a aparência. Dois cliques dão um nome a ela.',
            style='CardSmall.TLabel',
            justify='left',
            wraplength=px(250),
        )
        self.sections_hint.pack(anchor='w', fill='x', pady=(px(2), px(6)))
        self.section_list = RowList(card, self.app, rows=7, on_drag=self.drag_to_row)
        self.section_list.pack(fill='both', expand=True)
        self.section_list.bind('<<ListboxSelect>>', self.section_clicked)
        tools = ttk.Frame(card, style='Surface.TFrame')
        tools.pack(fill='x', pady=(px(8), 0))
        tools.columnconfigure(0, weight=1, uniform='move')
        tools.columnconfigure(1, weight=1, uniform='move')
        self.up_button = ttk.Button(
            tools, text='Subir', compound='left', style='CardChip.TButton', command=lambda: self.move(-1)
        )
        self.up_button.grid(row=0, column=0, sticky='ew', padx=(0, px(3)))
        self.down_button = ttk.Button(
            tools, text='Descer', compound='left', style='CardChip.TButton', command=lambda: self.move(1)
        )
        self.down_button.grid(row=0, column=1, sticky='ew', padx=(px(3), 0))
        self.apply_icons()
        actions = ttk.Frame(card, style='Surface.TFrame')
        actions.pack(fill='x', pady=(px(6), 0))
        actions.columnconfigure(0, weight=1, uniform='edit')
        actions.columnconfigure(1, weight=1, uniform='edit')
        self.add_button = ttk.Button(
            actions,
            text='+ Adicionar',
            style='Down.CardChip.TButton',
            command=lambda: self.add_menu.toggle(),
        )
        self.add_button.grid(row=0, column=0, sticky='ew', padx=(0, px(3)))
        self.remove_button = ttk.Button(
            actions, text='Remover', style='CardChip.TButton', command=self.remove
        )
        self.remove_button.grid(row=0, column=1, sticky='ew', padx=(px(3), 0))
        self.rename_part_button = ttk.Button(
            actions, text='Renomear…', style='CardChip.TButton', command=self.rename_section
        )
        self.rename_part_button.grid(row=1, column=0, sticky='ew', padx=(0, px(3)), pady=(px(6), 0))
        self.copy_part_button = ttk.Button(
            actions, text='Duplicar parte', style='CardChip.TButton', command=self.duplicate_section
        )
        self.copy_part_button.grid(row=1, column=1, sticky='ew', padx=(px(3), 0), pady=(px(6), 0))
        edits = [self.add_button, self.remove_button, self.rename_part_button, self.copy_part_button]
        laid = [2]  # columns in use now

        def fit_edits(event: Any) -> None:
            # Two per row while their words fit whole; one per row at large text sizes.
            if event.widget is not actions:
                return
            columns = 2 if max(b.winfo_reqwidth() for b in edits) * 2 + px(6) <= event.width else 1
            if columns == laid[0]:
                return
            laid[0] = columns
            actions.columnconfigure(
                1, weight=1 if columns == 2 else 0, uniform='edit' if columns == 2 else ''
            )
            for i, b in enumerate(edits):
                left = i % columns == 0
                b.grid(
                    row=i // columns,
                    column=i % columns,
                    sticky='ew',
                    padx=(0, px(3)) if columns == 2 and left else (px(3), 0) if columns == 2 else 0,
                    pady=(px(6), 0) if i >= columns else 0,
                )

        actions.bind('<Configure>', fit_edits, add='+')
        self.section_list.bind('<<RowActivate>>', lambda e: self.rename_section(), add='+')
        self.add_menu = MenuPanel(self.app, self.add_button, align='left')
        for kind, (label, _, _) in KINDS.items():
            self.add_menu.add_command(label=label, command=partial(self.add, kind))

    def apply_icons(self) -> None:
        """The arrows of Subir and Descer, in the colours of the theme."""
        for button, icon in ((self.up_button, 'chevron_up'), (self.down_button, 'chevron_down')):
            button.configure(image=self.app.button_icon(icon, 16, self.app.colors['muted']))

    def drag_to_row(self, index: int) -> None:
        if index >= 0 and index != self.selected:
            self.drag_to(index)

    def build_editor(self, page: Any, look: Any) -> None:
        """The Texto and Aparência tabs (labels re-wrap to the page width)."""
        wrap = self.app.px(340)
        self.wrapping = []

        for tab in (page, look):
            on_width(tab, partial(self.rewrap, tab))
        self.build_text_tab(page, wrap)
        # Aparência is built the first time it is needed (see ``ensure_look``).
        self.look_vars, self.look_options, self.style_widgets = {}, {}, []
        self.look_title = tk.StringVar(master=self.window)
        self.look_built = False

    def rewrap(self, page: Any, width: int) -> None:
        """Wrap the texts of one tab to its page (the tab out of sight may have another width)."""
        inside = f'{page}.'
        for label, inset in self.wrapping:
            if str(label).startswith(inside) and label.winfo_exists():
                label.configure(wraplength=max(self.app.px(120), width - inset))
        if page is self.text_page.inner:
            self.hint_box.room_for(max(self.hints, key=len, default=''))

    def tab_changed(self, _event: Any = None) -> None:
        if self.tabs.select() == str(self.look_page):
            self.ensure_look()

    def ensure_look(self) -> None:
        """Build the Aparência tab if it isn't yet: when it is chosen, or in a quiet moment."""
        if self.look_built or not self.window.winfo_exists():
            return
        self.look_built = True
        look = self.look_page.inner
        with batched(self.look_page):
            self.build_look_tab(look)
            width = look.winfo_width()
            if width > 1:  # already on the screen: the texts wrap to it from the start
                self.rewrap(look, width)
            self.fill_look()

    @property
    def vars(self) -> dict[str, tuple[Any, Any, Any]]:
        """Aparência's fields: ``{key: (variable, label → value, value → label)}``."""
        self.ensure_look()
        return self.look_vars

    @property
    def option_vars(self) -> dict[str, tk.Variable]:
        """The switches for the whole template."""
        self.ensure_look()
        return self.look_options

    def build_text_tab(self, page: Any, wrap: Any) -> None:
        """Texto: the part's text, the automatic-information chips and the letter-case chips."""
        app, px = self.app, self.app.px
        self.readonly_note = app.card(page, 'Inset.TFrame')
        note = ttk.Label(
            self.readonly_note,
            text='O Modelo Padrão vem com o programa e não muda. Para criar o seu, faça uma cópia.',
            style='Inset.TLabel',
            wraplength=wrap,
            justify='left',
        )
        note.pack(anchor='w')
        self.wrapping.append((note, px(64)))
        ttk.Button(
            self.readonly_note,
            text='Fazer uma cópia para mudar',
            style='CardPrimary.TButton',
            command=self.duplicate,
        ).pack(anchor='w', pady=(px(8), 0))
        self.editor_title = tk.StringVar(master=self.window)
        self.editor_heading = ttk.Label(
            page, textvariable=self.editor_title, style='CardTitle.TLabel', justify='left'
        )
        self.editor_heading.pack(anchor='w', pady=(px(4), px(6)))
        self.wrapping.append((self.editor_heading, px(36)))  # a long part name wraps, never cut
        text_label = ttk.Label(
            page,
            text='Texto desta parte (cada linha vira uma linha no Word)',
            style='Card.TLabel',
            justify='left',
        )
        text_label.pack(anchor='w')
        self.wrapping.append((text_label, px(36)))
        holder = ttk.Frame(page, style='Surface.TFrame')
        holder.pack(fill='x', pady=(px(4), 0))
        self.section_text = app.textbox(holder, height=6)
        self.section_text.bind('<<Modified>>', self.text_changed)
        ttk.Label(page, text='Clique para colocar no texto:', style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(10), px(4))
        )
        chips = ttk.Frame(page, style='Surface.TFrame')
        chips.pack(fill='x')
        self.chips_frame = chips
        self.wildcard_hint = tk.StringVar(master=self.window, value='')
        self.chips = []
        self.wildcard_chips = []
        self.hints: set[str] = set()
        for wildcard, label, hint in WILDCARDS:
            b = ttk.Button(
                chips,
                text=label,
                style='CardChip.TButton',
                command=partial(self.insert_wildcard, wildcard),
            )
            self.hint_on(b, f'{wildcard} — {hint}')
            self.chips.append(b)
            self.wildcard_chips.append(b)
        self.standard_chips = len(self.wildcard_chips)
        self.build_variable_chips()
        # Reserved room for the hint: pointing at a chip never pushes the rest of the page down.
        self.hint_box = SteadyText(
            page,
            self.wildcard_hint,
            'CardSmall.TLabel',
            'Surface.TFrame',
            lines=3,
            wraplength=wrap,
            justify='left',
        )
        self.hint_box.pack(fill='x')
        self.wrapping.append((self.hint_box.label, px(36)))
        case_label = ttk.Label(
            page,
            text='Mudar as letras só de um pedaço (selecione o pedaço no texto e clique):',
            style='CardSmall.TLabel',
            justify='left',
        )
        case_label.pack(anchor='w', pady=(px(8), px(4)))
        self.wrapping.append((case_label, px(36)))
        case_chips = ttk.Frame(page, style='Surface.TFrame')
        case_chips.pack(fill='x')
        self.case_frame = case_chips
        self.case_chips = []
        for mode, label in (
            ('upper', 'MAIÚSCULAS'),
            ('lower', 'minúsculas'),
            ('sentence', 'Primeira maiúscula'),
            ('first', 'Sempre maiúscula'),
        ):
            b = ttk.Button(
                case_chips, text=label, style='CardChip.TButton', command=partial(self.wrap_case, mode)
            )
            self.hint_on(b, f'Coloca {open_tag(mode)} e {close_tag(mode)} em volta do pedaço escolhido.')
            self.chips.append(b)
            self.case_chips.append(b)
        self.chip_columns = None
        chips.bind('<Configure>', self.lay_chips, add='+')
        self.lay_chips()

    def build_look_tab(self, look: Any) -> None:
        """Aparência: font, size, colours, alignment, list style, emphasis; options of the whole template."""
        px = self.app.px
        look_heading = ttk.Label(look, textvariable=self.look_title, style='CardTitle.TLabel', justify='left')
        look_heading.pack(anchor='w', pady=(px(4), px(2)))
        self.wrapping.append((look_heading, px(36)))
        look_note = ttk.Label(
            look,
            text='Vale para a parte escolhida à esquerda. A prévia mostra o resultado na hora.',
            style='CardSmall.TLabel',
            justify='left',
        )
        look_note.pack(anchor='w', pady=(0, px(8)))
        self.wrapping.append((look_note, px(36)))

        def grid_frame() -> ttk.Frame:
            frame = ttk.Frame(look, style='Surface.TFrame')
            frame.pack(fill='x')
            frame.columnconfigure(0, weight=1, uniform='look')
            frame.columnconfigure(1, weight=1, uniform='look')
            return frame

        grid = grid_frame()

        def combo(row: int, col: int, key: str, label: str, choices: Any) -> None:
            cell = ttk.Frame(grid, style='Surface.TFrame')
            cell.grid(row=row, column=col, sticky='ew', padx=(0, px(10)), pady=(0, px(8)))
            # Wraps (never cut) when large text leaves the half-width cell narrow.
            name = ttk.Label(cell, text=label, style='CardSmall.TLabel', justify='left')
            wrap_with(name, cell, minimum=px(60)).pack(anchor='w')
            labels = [str(v) if not isinstance(v, tuple) else v[1] for v in choices]
            values = [v if not isinstance(v, tuple) else v[0] for v in choices]
            var = tk.StringVar(master=self.window)
            box = ttk.Combobox(cell, textvariable=var, values=labels, state='readonly', height=12)
            box.pack(fill='x')
            box.bind('<<ComboboxSelected>>', lambda e: self.style_changed(), add='+')
            self.look_vars[key] = (
                var,
                dict(zip(labels, values, strict=True)),
                dict(zip(values, labels, strict=True)),
            )
            self.style_widgets.append(box)

        combo(0, 0, 'font', 'Letra', FONTS)
        combo(0, 1, 'size', 'Tamanho', SIZES)
        # The colors as squares to click (with their names), plus "Outra cor…" for any color.
        self.swatches = ColorSwatches(look, self.app, on_pick=lambda _value: self.style_changed())
        self.swatches.frame.pack(fill='x', pady=(0, px(10)))
        self.wrapping.append((self.swatches.warning_label, px(36)))
        grid = grid_frame()
        combo(0, 0, 'highlight', 'Fundo das letras', HIGHLIGHTS)
        combo(0, 1, 'align', 'Alinhamento', ALIGNMENTS)
        combo(1, 0, 'space_after', 'Espaço entre linhas', SPACING)
        combo(1, 1, 'list', 'Lista', LISTS)
        combo(2, 0, 'case', 'Letras', CASES)
        marks = ttk.Frame(look, style='Surface.TFrame')
        marks.pack(fill='x', pady=(px(2), 0))
        emphasis = []
        for key, label in (('bold', 'Negrito'), ('italic', 'Itálico'), ('underline', 'Sublinhado')):
            var = tk.BooleanVar(master=self.window)
            b = ttk.Checkbutton(
                marks, text=label, variable=var, style='Card.TCheckbutton', command=self.style_changed
            )
            emphasis.append(b)
            self.look_vars[key] = (var, None, None)
            self.style_widgets.append(b)
        flow_with(marks, emphasis, gap=px(14))  # a second line rather than a cut word (large text)
        # Switches whose words wrap beside them (never cut when the column is narrow).
        for key, label, top in (
            ('blank_after', 'Linha em branco depois desta parte', 8),
            ('divider', 'Linha fina depois desta parte', 6),
        ):
            var = tk.BooleanVar(master=self.window)
            b = worded_switch(
                look,
                label,
                var,
                switch_style='CardSwitch.TCheckbutton',
                label_style='Card.TLabel',
                command=self.style_changed,
                minimum=px(100),
                pady=(px(top), 0),
            )
            self.look_vars[key] = (var, None, None)
            self.style_widgets.append(b)

        ttk.Label(look, text='No modelo inteiro', style='CardTitle.TLabel').pack(
            anchor='w', pady=(px(16), px(2))
        )
        for key, label in (('video_links', 'Link do vídeo clicável'), ('profile_links', 'Perfil clicável')):
            var = tk.BooleanVar(master=self.window)
            b = ttk.Checkbutton(
                look,
                text='  ' + label,
                variable=var,
                style='CardSwitch.TCheckbutton',
                command=self.options_changed,
            )
            b.pack(anchor='w', pady=(px(4), 0))
            self.look_options[key] = var
            self.style_widgets.append(b)

    def build_variable_chips(self) -> None:
        """Her own variables as chips after the built-in ones, then "Minhas variáveis…"."""
        for b in self.wildcard_chips[self.standard_chips :]:
            if b in self.chips:
                self.chips.remove(b)
            b.destroy()
        del self.wildcard_chips[self.standard_chips :]
        self.named_chips: dict[Any, str] = {}  # her words, which can be long, whole
        for name in self.variables.names():
            word = '{' + name + '}'
            b = ttk.Button(
                self.chips_frame,
                text=word,
                style='CardChip.TButton',
                command=partial(self.insert_wildcard, word),
            )
            self.named_chips[b] = word
            self.hint_on(b, f'{word} — sua variável (muda em Minhas variáveis)')
            self.chips.append(b)
            self.wildcard_chips.append(b)
        manage = ttk.Button(
            self.chips_frame, text='Minhas variáveis…', style='CardChip.TButton', command=self.open_variables
        )
        self.hint_on(manage, 'Crie palavras suas, como {intro}, com uma ou várias opções.')
        self.chips.append(manage)
        self.wildcard_chips.append(manage)
        self.chip_columns = None
        if hasattr(self, 'case_frame'):
            self.lay_chips()

    def hint_on(self, widget: Any, text: str) -> None:
        """Show ``text`` under the chips while the pointer (or the keyboard) is on ``widget``."""
        self.hints.add(text)
        for sequence in ('<Enter>', '<FocusIn>'):
            widget.bind(sequence, lambda _event: self.hint_box.show(text), add='+')

    def open_variables(self) -> None:
        """Minhas variáveis: create or change her variables, then refresh the chips and preview."""
        window = VariablesWindow(
            self.app, self.window, on_change=self.variables_changed, on_rename=self.variable_renamed
        )
        run_modal(self.app, window.window)
        self.variables_changed()

    def variables_changed(self) -> None:
        if not self.window.winfo_exists():
            return
        self.build_variable_chips()
        self.highlight_text()  # a new variable stops being amber at once
        self.reshuffle()
        notes = self.notes()
        self.status.set(notes[0] if notes else '')

    def reshuffle(self) -> None:
        """Sortear outro exemplo: other options of her variables in the preview."""
        self.sample_values = self.variables.sample()
        self.refresh_preview()
        self.update_shuffle_button()

    def update_shuffle_button(self) -> None:
        button = getattr(self, 'shuffle_button', None)
        if button is None:
            return
        several = any(len([o for o in v['options'] if o.strip()]) > 1 for v in self.variables.load())
        if several and not button.winfo_manager():
            button.pack(anchor='w', pady=(0, self.app.px(8)))
        elif not several and button.winfo_manager():
            button.pack_forget()

    def lay_chips(self, event: Any = None) -> None:
        """One to three chips per row: as many as fit their widest words whole (measured, since
        letters differ from computer to computer and the text size can be large)."""
        px = self.app.px
        width = event.width if event is not None else self.chips_frame.winfo_width()
        if width > 1:  # a very long name ends in "…" (whole in the hint below the words)
            fit_buttons(self.named_chips, self.wildcard_chips[-1], width - px(4))
        everyone = [*self.wildcard_chips, *self.case_chips]
        widest = max((b.winfo_reqwidth() for b in everyone), default=0) + px(4)
        columns = 3 if width >= px(560) else 2
        while columns > 1 and widest * columns > width:
            columns -= 1
        if columns == self.chip_columns:
            return
        self.chip_columns = columns
        for frame, buttons in ((self.chips_frame, self.wildcard_chips), (self.case_frame, self.case_chips)):
            for col in range(3):
                used = col < columns
                frame.columnconfigure(col, weight=1 if used else 0, uniform='chip' if used else '')
            for i, b in enumerate(buttons):
                b.grid(row=i // columns, column=i % columns, sticky='ew', padx=(0, px(4)), pady=(0, px(4)))

    def build_preview(self, parent: Any) -> None:
        px = self.app.px
        head = ttk.Frame(parent, style='Surface.TFrame')
        head.pack(fill='x')
        ttk.Label(head, text='Prévia', style='CardTitle.TLabel').pack(side='left')
        self.word_button = ttk.Button(
            head, text='Ver no Word', style='Card.TButton', command=self.open_in_word
        )
        self.word_button.pack(side='right')
        note = ttk.Label(
            parent,
            text='Com uma receita de exemplo. Seu nome vem de Configurações → Aparência; o perfil e a frase de '
            'divulgação, de Configurações → Documentos (as linhas com eles somem enquanto estiverem vazios).',
            style='CardSmall.TLabel',
            wraplength=px(300),
            justify='left',
        )
        note.pack(anchor='w', pady=(px(4), px(8)))
        on_width(parent, lambda width: note.configure(wraplength=max(px(120), width - px(36))))
        holder = ttk.Frame(parent, style='Surface.TFrame')  # empty (no height) without variables
        holder.pack(fill='x')
        self.shuffle_button = ttk.Button(
            holder, text='Sortear outro exemplo', style='Card.TButton', command=self.reshuffle
        )
        self.preview = DocPreview(self.app, parent)
        self.update_shuffle_button()
