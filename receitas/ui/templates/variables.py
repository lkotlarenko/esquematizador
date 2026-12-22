"""Minhas variáveis: the window to create, change, rename and delete her own variables.

Each option has its own row (+ Adicionar opção / Tirar); the magic words and her other variables
are chips she clicks to put into the option being written, and an example shows how it turns out.
Each variable becomes a chip in the template editor (``{intro}``). Changes are saved when she
clicks **Salvar**; renaming also updates every template of hers that used the old name.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any

from receitas.documents.formatting import options as brand_options
from receitas.documents.template import SAMPLE_RECIPE, newer_values, pieces_for, values_for
from receitas.documents.templates import WILDCARD_NAMES, TemplateLibrary, is_builtin
from receitas.documents.variables import (
    MAX_OPTIONS,
    MAX_VARIABLES,
    MODES,
    VariableError,
    VariableLibrary,
    check_name,
    copy_name,
    fallbacks,
    nesting_notes,
    rename_in_text,
    usable,
)
from receitas.domain.text import plural
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback, present, scrolling, window_size
from receitas.ui.guide import topic
from receitas.ui.helptip import HelpTip
from receitas.ui.modal import belong_to, run_modal
from receitas.ui.redraw import batched
from receitas.ui.rowlist import RowList
from receitas.ui.steady import SteadyText, on_width
from receitas.ui.textfit import WordedChoice, fit_buttons, wrap_with


def rename_everywhere(library: TemplateLibrary, old: str, new: str) -> int:
    """Use the new name in all her templates (the built-in one has no variables). Returns how many."""
    changed = 0
    for name in library.names():
        if is_builtin(name):
            continue
        try:
            data = library.get(name)
        except Exception:  # an unreadable template is left alone
            continue
        texts = [s['text'] for s in data['sections']]
        for section in data['sections']:
            section['text'] = rename_in_text(section['text'], old, new)
        if [s['text'] for s in data['sections']] != texts:
            library.save(data, old_name=name)
            changed += 1
    return changed


class OptionBox:
    """One option of a variable: a box that wraps its words and grows from 2 to 6 lines as she types.

    Tab and Shift+Tab move between boxes and buttons (they never type a tab); Enter starts a new
    line inside the option; Ctrl+Enter adds another option (set up by the window).
    """

    MIN_LINES, MAX_LINES = 2, 6

    def __init__(self, parent: tk.Misc, app: Any, text: str, on_change: Callable[[], object]) -> None:
        self.on_change = on_change
        self.text = tk.Text(parent, height=self.MIN_LINES, width=10, wrap='word', undo=True)
        app.apply_text_style(self.text)
        self.text.insert('1.0', text)
        self.text.edit_modified(False)
        self.text.bind('<<Modified>>', self._changed, add='+')
        self.text.bind('<Configure>', lambda _event: self.fit(), add='+')
        self.text.bind('<Tab>', lambda _event: self._move(1))
        self.text.bind('<Shift-Tab>', lambda _event: self._move(-1))
        self.text.bind('<ISO_Left_Tab>', lambda _event: self._move(-1))

    def get(self) -> str:
        """The option as written."""
        return str(self.text.get('1.0', 'end-1c'))

    def set(self, value: str) -> None:
        """Replace the option's words."""
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', value)
        self.fit()
        self.on_change()

    def fit(self) -> None:
        """As tall as the words need (2 to 6 lines), so long options are fully visible."""
        try:
            counted = self.text.count('1.0', 'end', 'displaylines')
        except tk.TclError:
            return
        lines = int(counted[0]) if isinstance(counted, tuple) else int(counted or 1)
        wanted = max(self.MIN_LINES, min(self.MAX_LINES, lines))
        if int(self.text.cget('height')) != wanted:
            self.text.configure(height=wanted)

    def _changed(self, _event: object = None) -> None:
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        self.fit()
        self.on_change()

    def _move(self, step: int) -> str:
        target = self.text.tk_focusNext() if step > 0 else self.text.tk_focusPrev()
        if target is not None:
            target.focus_set()
        return 'break'


class VariablesWindow:
    """The 'Minhas variáveis' window. ``on_change()`` runs after anything was saved."""

    def __init__(
        self,
        app: Any,
        parent: tk.Misc,
        on_change: Callable[[], object] | None = None,
        on_rename: Callable[[str, str], object] | None = None,
    ) -> None:
        self.app = app
        self.on_change = on_change
        self.on_rename = on_rename  # the open template editor follows a rename too (see rename)
        self.library = VariableLibrary(app.home)
        self.templates = TemplateLibrary(app.home)
        self.variables = self.library.load()
        self.index: int | None = None
        px = app.px
        w = self.window = tk.Toplevel(parent)
        present.prepare(app, w)  # invisible until it is complete
        belong_to(w, parent.winfo_toplevel())
        w.title('Minhas variáveis')
        w.configure(bg=app.colors['bg'])
        # Generous by default and resizable, always inside the screen (1366×768 at 150 % included).
        width = min(px(1120), w.winfo_screenwidth() - 40)
        height = min(px(840), w.winfo_screenheight() - 80)
        window_size.centre(w, parent.winfo_toplevel(), width, height)
        w.minsize(min(px(760), width), min(px(560), height))
        present.stage(w)  # at its real size already: everything below is laid out once
        outer = ttk.Frame(w, padding=app.space('xl'))
        outer.pack(fill='both', expand=True)
        title_row = ttk.Frame(outer)
        title_row.pack(anchor='w', fill='x')
        ttk.Label(title_row, text='Minhas variáveis', style='Title.TLabel').pack(side='left')
        HelpTip(
            app,
            title_row,
            'Crie uma palavra, como {intro}, e escreva várias opções para ela. Em cada receita, o programa '
            'escolhe uma opção diferente, sem repetir em seguida. Depois é só clicar na palavra no modelo.',
            title='Como as variáveis funcionam',
            topic=topic('Minhas variáveis'),
        ).pack(side='left', padx=(px(6), 0))
        intro = ttk.Label(
            outer,
            text='Palavras suas para os modelos, como {intro}. Uma opção pode usar as palavras mágicas e as suas '
            'outras variáveis: é só clicar nelas.',
            style='Sub.TLabel',
            justify='left',
        )
        intro.pack(anchor='w', fill='x', pady=(px(4), px(12)))
        on_width(outer, lambda width: intro.configure(wraplength=max(px(200), width - px(72))))
        footer = ttk.Frame(outer)
        footer.pack(side='bottom', fill='x', pady=(px(12), 0))
        self.status = tk.StringVar(master=w)
        ttk.Label(footer, textvariable=self.status, style='Small.TLabel').pack(side='left')
        ttk.Button(footer, text='Fechar', style='Ghost.TButton', command=self.close).pack(side='right')
        body = ttk.Frame(outer)
        body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsw', padx=(0, px(14)))
        self.list = RowList(left, app, rows=8)
        self.list.bind('<<ListboxSelect>>', lambda e: self.choose(), add='+')
        # The button first, at the bottom: in a short window the list gives way, never the button.
        ttk.Button(left, text='+ Nova variável', style='Card.TButton', command=self.new).pack(
            side='bottom', fill='x', pady=(px(8), 0)
        )
        self.list.pack(fill='both', expand=True)
        # The names are short: more room for the options, above all in a narrow window.
        on_width(body, lambda width: self.list.canvas.configure(width=px(280 if width >= px(880) else 190)))
        right = self.form = app.card(body, 'Card.TFrame')
        right.grid(row=0, column=1, sticky='nsew')
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        # The name and every action stay at the top, always visible (the actions on their own line
        # when the name leaves them no room).
        self.head = ttk.Frame(right, style='Surface.TFrame')
        self.head.grid(row=0, column=0, sticky='ew', pady=(0, px(10)))
        self.head.columnconfigure(0, weight=1)
        self.name_text = tk.StringVar(master=w)
        ttk.Label(self.head, textvariable=self.name_text, style='CardTitle.TLabel').grid(
            row=0, column=0, sticky='w'
        )
        head = self.actions = ttk.Frame(self.head, style='Surface.TFrame')
        # Everything else scrolls when the window is too short for it (large letters, small screen);
        # with room to spare the list of options takes it.
        self.page = scrolling.ScrollFrame(right, app, 'Surface.TFrame')
        self.page.grid(row=1, column=0, sticky='nsew')
        page = self.page.inner
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=1)
        self.page.canvas.bind(
            '<Configure>', lambda e: page.rowconfigure(0, weight=1, minsize=e.height), add='+'
        )
        self.save_button = ttk.Button(
            head, text='Salvar', style='CardPrimary.TButton', command=self.save, width=0
        )
        self.save_button.pack(side='right')
        self.delete_button = ttk.Button(
            head, text='Apagar', style='Card.TButton', command=self.delete, width=0
        )
        self.delete_button.pack(side='right', padx=(0, px(6)))
        self.rename_button = ttk.Button(
            head, text='Renomear', style='Card.TButton', command=self.rename, width=0
        )
        self.rename_button.pack(side='right', padx=(0, px(4)))
        self.copy_button = ttk.Button(
            head, text='Duplicar', style='Card.TButton', command=self.duplicate, width=0
        )
        self.copy_button.pack(side='right', padx=(0, px(4)))
        on_width(self.head, self.fit_head)
        # Left: the options, one row each, and how one is chosen.
        options = ttk.Frame(page, style='Surface.TFrame')
        options.columnconfigure(0, weight=1)
        options.rowconfigure(2, weight=1)
        ttk.Label(options, text='Opções', style='CardSmall.TLabel').grid(row=0, column=0, sticky='w')
        hint = ttk.Label(
            options,
            text='Cada opção numa linha própria. Com várias, o programa escolhe uma para cada receita.',
            style='CardSmall.TLabel',
            justify='left',
        )
        hint.grid(row=1, column=0, sticky='ew', pady=(0, px(6)))
        on_width(options, lambda width: hint.configure(wraplength=max(px(160), width - px(8))))
        frame = ttk.Frame(options, style='Surface.TFrame')
        frame.grid(row=2, column=0, sticky='nsew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.rows_canvas = tk.Canvas(frame, highlightthickness=0, borderwidth=0, bg=app.colors['surface'])
        self.rows_canvas.grid(row=0, column=0, sticky='nsew')
        bar = ttk.Scrollbar(frame, orient='vertical', command=self.rows_canvas.yview)
        bar.grid(row=0, column=1, sticky='ns')
        self.rows_canvas.configure(yscrollcommand=bar.set, height=px(170))
        scrolling.register(self.rows_canvas, px(32))
        self.rows_frame = ttk.Frame(self.rows_canvas, style='Surface.TFrame')
        self.rows_window = self.rows_canvas.create_window((0, 0), window=self.rows_frame, anchor='nw')
        self.rows_frame.bind(
            '<Configure>', lambda e: self.rows_canvas.configure(scrollregion=self.rows_canvas.bbox('all'))
        )
        self.rows_canvas.bind(
            '<Configure>', lambda e: self.rows_canvas.itemconfigure(self.rows_window, width=e.width)
        )
        self.option_vars: list[OptionBox] = []
        self.option_entries: list[tk.Text] = []
        self.focused = 0
        self.add_button = ttk.Button(
            options, text='+ Adicionar opção', style='Card.TButton', command=self.add_option
        )
        self.add_button.grid(row=3, column=0, sticky='w', pady=(px(8), 0))
        modes = ttk.Frame(options, style='Surface.TFrame')
        modes.grid(row=4, column=0, sticky='ew', pady=(px(12), 0))
        ttk.Label(modes, text='Quando houver várias opções:', style='CardSmall.TLabel').pack(anchor='w')
        self.mode = tk.StringVar(master=w, value='bag')
        for key, label in MODES:
            self._mode_choice(modes, key, label)
        # What to write when the chosen option turns out empty (for example, it uses {perfil} and
        # there is no profile): optional; without it, the line is left out as before.
        empty = ttk.Frame(options, style='Surface.TFrame')
        empty.grid(row=5, column=0, sticky='ew', pady=(px(12), 0))
        fallback_title = ttk.Label(
            empty, text='Se ficar em branco, escrever (opcional):', style='CardSmall.TLabel', justify='left'
        )
        wrap_with(fallback_title, empty, inset=px(8)).pack(anchor='w', fill='x')
        self.fallback = tk.StringVar(master=w)
        self.fallback_entry = ttk.Entry(empty, textvariable=self.fallback)
        self.fallback_entry.pack(fill='x', pady=(px(4), 0))
        self.fallback_entry.bind('<FocusIn>', lambda _event: self.page.see(self.fallback_entry), add='+')
        self.fallback.trace_add('write', lambda *_: self.update_example())
        fallback_hint = ttk.Label(
            empty,
            text='Sem isso, a linha com a variável fica de fora do documento quando ela fica vazia.',
            style='CardSmall.TLabel',
            justify='left',
        )
        fallback_hint.pack(anchor='w', fill='x', pady=(px(2), 0))
        on_width(empty, lambda width: fallback_hint.configure(wraplength=max(px(160), width - px(8))))
        # Right: words to click (no names to remember) and how the option turns out.
        words = ttk.Frame(page, style='Surface.TFrame')
        words.columnconfigure(0, weight=1)

        def side_by_side(width: int) -> None:
            """The words beside the options, or below them when the two would be squeezed."""
            beside = width >= px(560)
            page.columnconfigure(1, weight=0, minsize=px(300) if beside else 0)  # the chips wrap inside
            options.grid(row=0, column=0, sticky='nsew', padx=(0, px(16) if beside else px(8)))
            if beside:
                words.grid(row=0, column=1, sticky='nsew', padx=0, pady=0)
            else:
                words.grid(row=1, column=0, sticky='nsew', padx=(0, px(8)), pady=(px(16), 0))

        on_width(self.page.canvas, side_by_side)
        ttk.Label(words, text='Clique para colocar na opção:', style='CardSmall.TLabel').grid(
            row=0, column=0, sticky='w', pady=(0, px(6))
        )
        self.chips_frame = ttk.Frame(words, style='Surface.TFrame')
        self.chips_frame.grid(row=1, column=0, sticky='ew')
        self.chips_frame.bind('<Configure>', lambda e: self.lay_chips(e.width), add='+')
        self.chips: list[ttk.Button] = []
        self.named_chips: dict[Any, str] = {}  # her words, which can be long, whole
        self.chip_width = 0
        preview = ttk.Frame(words, style='Inset.TFrame', padding=px(10))
        preview.grid(row=2, column=0, sticky='ew', pady=(px(12), 0))
        ttk.Label(preview, text='Exemplo de como fica:', style='InsetSmall.TLabel').pack(anchor='w')
        self.example = tk.StringVar(master=w)
        # Reserved room (it grows for a longer example, never shrinks): nothing below jumps.
        example_box = SteadyText(
            preview, self.example, 'Inset.TLabel', 'Inset.TFrame', lines=3, delay_ms=0, justify='left'
        )
        example_box.pack(fill='x')
        self.example_label = example_box.label
        self.test_button = ttk.Button(
            words, text='Testar: próximas 3 receitas', style='CardChip.TButton', command=self.test
        )
        self.test_button.grid(row=3, column=0, sticky='w', pady=(px(8), 0))
        on_width(preview, lambda width: self.example_label.configure(wraplength=max(px(120), width - px(24))))
        w.bind('<Escape>', lambda e: self.close())
        w.protocol('WM_DELETE_WINDOW', self.close)
        self.fill_list(0 if self.variables else None)
        present.present(app, w)  # appears complete, in one frame

    def fit_head(self, width: int) -> None:
        """The actions beside the name, or whole on their own line when both don't fit."""
        style = ttk.Style(self.window).lookup('CardTitle.TLabel', 'font')
        name = tkfont.Font(root=self.window, font=style).measure(self.name_text.get())
        gap = self.app.px(12)
        if name + gap + self.actions.winfo_reqwidth() <= width:
            self.actions.grid(row=0, column=1, sticky='e', padx=(gap, 0), pady=0)
        else:
            self.actions.grid(row=1, column=0, sticky='w', padx=0, pady=(self.app.px(6), 0))

    def _mode_choice(self, parent: tk.Misc, key: str, label: str) -> None:
        """One way of choosing the option; its words wrap, and clicking them picks it too."""
        px = self.app.px
        row = ttk.Frame(parent, style='Surface.TFrame')
        row.pack(fill='x', pady=px(1))
        button = WordedChoice(row, variable=self.mode, value=key, style='Card.TRadiobutton')
        button.pack(side='left', anchor='n')
        words = ttk.Label(row, text=label, style='Card.TLabel', justify='left', cursor='hand2')
        wrap_with(words, row, inset=px(36)).pack(
            side='left', anchor='w', fill='x', expand=True, padx=(px(2), 0)
        )
        words.bind('<Button-1>', lambda _event: button.invoke())
        button.label = words

    # --- the list -------------------------------------------------------------------
    def fill_list(self, select: int | None) -> None:
        """Show the variables, with how many options each has."""
        self.list.delete(0, 'end')
        for var in self.variables:
            count = len(usable(var['options']))
            self.list.insert('end', f'{{{var["name"]}}}  ·  {plural(count, "opção", "opções")}')
        self.index = select
        if select is not None and self.variables:
            self.list.selection_set(select)
        self.show_form()

    def choose(self) -> None:
        """Another variable was clicked (unsaved changes are kept by asking first)."""
        picked = self.list.curselection()
        if not picked or picked[0] == self.index:
            return
        if self.dirty() and feedback.ask(
            self.app, 'Guardar as mudanças?', 'Você mudou esta variável e ainda não salvou.', confirm='Salvar'
        ):
            self.save()
        self.index = picked[0]
        with batched(self.window):  # the whole form changes: one repaint on Windows
            self.show_form()

    def show_form(self) -> None:
        """Fill the right side with the chosen variable (or explain how to start)."""
        index = self.index
        var = self.variables[index] if index is not None and index < len(self.variables) else None
        has = var is not None
        state = 'normal' if has else 'disabled'
        for button in (
            self.save_button,
            self.rename_button,
            self.copy_button,
            self.delete_button,
            self.add_button,
            self.test_button,
        ):
            button.configure(state=state)
        self.fallback_entry.configure(state=state)
        if var is not None:
            self.name_text.set('{' + var['name'] + '}')
            self.set_options(var['options'] or [''])
            self.mode.set(var['mode'])
            self.fallback.set(var.get('fallback', ''))
        else:
            self.name_text.set('Nenhuma variável ainda')
            self.set_options([])
            self.fallback.set('')
            self.status.set('Clique em "+ Nova variável" para criar a primeira.')
        if self.head.winfo_width() > 1:
            self.fit_head(self.head.winfo_width())  # another name, longer or shorter
        self.build_chips()
        self.update_example()

    # --- the option rows ------------------------------------------------------------------
    def set_options(self, options: list[str]) -> None:
        """One row per option (the old one-box layout's lines become rows)."""
        for child in self.rows_frame.winfo_children():
            child.destroy()
        self.option_vars, self.option_entries = [], []
        for text in options:
            self.add_option(text, focus=False)
        self.focused = 0

    def add_option(self, text: str = '', focus: bool = True) -> None:
        """+ Adicionar opção (a new box, ready for typing)."""
        if len(self.option_vars) >= MAX_OPTIONS:
            self.status.set(f'Dá para ter até {MAX_OPTIONS} opções em uma variável.')
            return
        px = self.app.px
        index = len(self.option_vars)
        row = ttk.Frame(self.rows_frame, style='Surface.TFrame')
        row.pack(fill='x', pady=(0, px(8)))
        # The button first, on the right, so a long option never squeezes it out of sight.
        ttk.Button(
            row, text='Tirar', style='CardLink.TButton', command=partial(self.remove_option, index), width=0
        ).pack(side='right', anchor='n', padx=(px(8), px(2)))
        box = OptionBox(row, self.app, text, on_change=self.update_example)
        box.text.pack(side='left', fill='x', expand=True)
        box.text.bind('<FocusIn>', lambda _event: self.focus_option(index), add='+')
        box.text.bind('<Control-Return>', self._another_option)
        self.option_vars.append(box)
        self.option_entries.append(box.text)
        if focus:
            box.text.focus_set()
            self.focus_option(index)
            # Scroll to the new row once it is laid out (no forced drawing pass in between).
            self.rows_canvas.after_idle(lambda: self.rows_canvas.yview_moveto(1.0))

    def _another_option(self, _event: object = None) -> str:
        self.add_option()
        return 'break'

    def remove_option(self, index: int) -> None:
        """Tirar: take this option out (the row disappears; nothing is saved until Salvar)."""
        texts = self.options_now(keep_empty=True)
        if 0 <= index < len(texts):
            del texts[index]
        self.set_options(texts or [''])
        self.update_example()

    def focus_option(self, index: int) -> None:
        self.focused = index
        self.update_example()

    def options_now(self, keep_empty: bool = False) -> list[str]:
        """The options as written right now (empty rows left out unless ``keep_empty``)."""
        texts = [v.get().strip() for v in self.option_vars]
        return texts if keep_empty else [t for t in texts if t][:MAX_OPTIONS]

    # --- words to click -------------------------------------------------------------------
    def build_chips(self) -> None:
        """The magic words and her other variables, as chips."""
        for chip in self.chips:
            chip.destroy()
        self.chips, self.named_chips = [], {}
        current = (
            self.variables[self.index]['name']
            if self.index is not None and self.index < len(self.variables)
            else ''
        )
        words = [w for w in WILDCARD_NAMES if w not in ('{ingredientes}', '{preparo}')]
        words += ['{' + v['name'] + '}' for v in self.variables if v['name'] != current]
        for word in words:
            chip = ttk.Button(
                self.chips_frame,
                text=word,
                style='CardChip.TButton',
                command=partial(self.insert_word, word),
                width=0,
            )
            self.chips.append(chip)
            if word not in WILDCARD_NAMES:
                self.named_chips[chip] = word
        self.chip_width = 0
        self.lay_chips(self.chips_frame.winfo_width())

    def lay_chips(self, width: int) -> None:
        """As many chips per row as fit (they wrap, never cut off)."""
        if width <= 1 or width == self.chip_width:
            return
        self.chip_width = width
        gap = self.app.px(6)
        if self.chips:  # a very long name ends in "…"
            fit_buttons(self.named_chips, self.chips[0], width)
        x = y = row_height = 0
        for chip in self.chips:
            w, h = chip.winfo_reqwidth(), chip.winfo_reqheight()
            if x and x + w > width:
                x, y, row_height = 0, y + row_height + gap, 0
            chip.place(x=x, y=y)
            x += w + gap
            row_height = max(row_height, h)
        self.chips_frame.configure(height=max(1, y + row_height))

    def insert_word(self, word: str) -> None:
        """Put the word where she is typing (or into the last option)."""
        if self.index is None or self.index >= len(self.variables):
            return
        if not self.option_entries:
            self.add_option()
        index = min(self.focused, len(self.option_entries) - 1)
        entry = self.option_entries[index]
        entry.insert('insert', word)
        entry.focus_set()
        self.update_example()

    def update_example(self) -> None:
        """How the option being written turns out, with a sample recipe and her other variables."""
        texts = self.options_now(keep_empty=True)
        if not texts or self.index is None or self.index >= len(self.variables):
            self.example.set('—')
            return
        text = texts[min(self.focused, len(texts) - 1)] or next((t for t in texts if t), '')
        if not text:
            self.example.set('Escreva uma opção para ver o exemplo.')
            return
        var = self.variables[self.index]
        name = '{' + var['name'] + '}'
        values = self.example_values()
        values[name] = text
        values.update(fallbacks([dict(var, fallback=self.fallback.get().strip())]))
        pieces = pieces_for(name, values, brand_options(self.app.settings)['social_handle'].strip())
        self.example.set(''.join(t for t, _ in pieces) or '(fica em branco)')

    def example_values(self) -> dict[str, str]:
        """Everything an example needs: her variables, the sample recipe and today's words."""
        settings = self.app.settings
        values: dict[str, str] = newer_values(SAMPLE_RECIPE, self.app.iso)
        values.update(self.library.sample())  # a variable of hers named like a new word wins
        values.update(fallbacks(self.variables))
        values.update(
            values_for(SAMPLE_RECIPE, self.app.iso, settings.get('author', ''), brand_options(settings))
        )
        return values

    def test(self) -> None:
        """Testar: what the next three recipes would get (as written now, saved or not)."""
        if self.index is None or self.index >= len(self.variables):
            return
        var = dict(
            self.variables[self.index],
            options=self.options_now(),
            mode=self.mode.get(),
            fallback=self.fallback.get().strip(),
        )
        values = self.example_values()
        handle = brand_options(self.app.settings)['social_handle'].strip()
        name = '{' + str(var['name']) + '}'
        lines = []
        for n, option in enumerate(self.library.upcoming(var), 1):
            values[name] = option
            values.update(fallbacks([var]))
            text = ''.join(t for t, _ in pieces_for(name, values, handle)) or '(fica em branco: a linha sai)'
            lines.append(f'{n}ª receita: {text}')
        self.example.set('\n'.join(lines))

    def dirty(self) -> bool:
        """True when the form differs from what is saved."""
        if self.index is None or self.index >= len(self.variables):
            return False
        var = self.variables[self.index]
        return (
            self.options_now() != usable(var['options'])
            or self.mode.get() != var['mode']
            or self.fallback.get().strip() != var.get('fallback', '')
        )

    # --- actions ----------------------------------------------------------------------
    def ask_name(self, title: str, initial: str = '') -> str | None:
        """Ask for a name (shown as {name}); None if she cancels."""
        app, px = self.app, self.app.px
        w, outer, buttons = feedback._dialog(app, title)
        ttk.Label(outer, text=title, style='Section.TLabel').pack(anchor='w')
        ttk.Label(
            outer, text='Nome (sem espaços; por exemplo: intro, despedida, dica_do_dia)', style='TLabel'
        ).pack(anchor='w', pady=(px(10), px(4)))
        var = tk.StringVar(master=w, value=initial)
        entry = ttk.Entry(outer, textvariable=var, width=40)
        entry.pack(fill='x')
        message = tk.StringVar(master=w)
        ttk.Label(outer, textvariable=message, style='Small.TLabel').pack(anchor='w', pady=(px(6), 0))
        result: dict[str, str | None] = {'value': None}
        taken = [v['name'] for v in self.variables if v['name'] != initial]

        def done(value: str | None) -> None:
            if value is not None:
                try:
                    value = check_name(value, taken)
                except VariableError as exc:
                    message.set(str(exc))
                    return
            result['value'] = value
            w.destroy()

        ttk.Button(
            buttons, text='Salvar nome', style='Primary.TButton', command=lambda: done(var.get())
        ).pack(side='right', padx=(px(8), 0))
        ttk.Button(buttons, text='Cancelar', style='Ghost.TButton', command=lambda: done(None)).pack(
            side='right'
        )
        w.bind('<Return>', lambda e: done(var.get()))
        w.bind('<Escape>', lambda e: done(None))
        w.protocol('WM_DELETE_WINDOW', lambda: done(None))
        feedback._show_centered(app, w)
        entry.select_range(0, 'end')
        run_modal(app, w, focus=entry)
        return result['value']

    def write(self, message: str) -> bool:
        """Save every variable; False (with a calm message) if the disk refused."""
        try:
            self.library.save(self.variables)
        except OSError as exc:
            diagnostic(self.app.home, exc, 'minhas variáveis')
            self.status.set('Não consegui guardar. Confira o espaço no computador e tente de novo.')
            return False
        notes = nesting_notes(self.library.load(), self.library.retired())
        self.status.set(message + (' ' + notes[0] if notes else ''))
        if self.on_change:
            self.on_change()
        return True

    def new(self) -> None:
        """+ Nova variável."""
        if len(self.variables) >= MAX_VARIABLES:
            self.status.set(f'Dá para ter até {MAX_VARIABLES} variáveis.')
            return
        name = self.ask_name('Nova variável')
        if name is None:
            return
        self.variables.append({'name': name, 'options': [], 'mode': 'bag'})
        if self.write(f'{{{name}}} criada. Escreva as opções e clique em Salvar.'):
            self.fill_list(len(self.variables) - 1)
            if self.option_entries:
                self.option_entries[0].focus_set()

    def save(self) -> None:
        """Salvar: the options and the way of choosing."""
        if self.index is None:
            return
        var = self.variables[self.index]
        var['options'] = self.options_now()
        var['mode'] = self.mode.get()
        if self.fallback.get().strip():
            var['fallback'] = self.fallback.get().strip()
        else:
            var.pop('fallback', None)
        if self.write(f'{{{var["name"]}}} guardada ✓'):
            self.fill_list(self.index)

    def duplicate(self) -> None:
        """Duplicar: a copy with the same options, right below, ready to change."""
        if self.index is None:
            return
        if len(self.variables) >= MAX_VARIABLES:
            self.status.set(f'Dá para ter até {MAX_VARIABLES} variáveis.')
            return
        if self.dirty():
            self.save()
        source = self.variables[self.index]
        name = copy_name(source['name'], [v['name'] for v in self.variables])
        copy_of = {**source, 'name': name, 'options': list(source['options'])}
        self.variables.insert(self.index + 1, copy_of)
        if self.write(f'Cópia criada: {{{name}}}. Mude as opções ou o nome quando quiser.'):
            self.fill_list(self.index + 1)
        else:
            self.variables.pop(self.index + 1)

    def rename(self) -> None:
        """Renomear: also in every template of hers that used the old name."""
        if self.index is None:
            return
        var = self.variables[self.index]
        old = var['name']
        new = self.ask_name('Renomear variável', old)
        if new is None or new == old:
            return
        var['name'] = new
        if not self.write(f'Agora ela se chama {{{new}}} ✓'):
            var['name'] = old
            return
        try:
            changed = rename_everywhere(self.templates, old, new)
        except OSError as exc:
            diagnostic(self.app.home, exc, 'renomear variável nos modelos')
            changed = 0
            self.status.set(f'Agora ela se chama {{{new}}}. Troque {{{old}}} por {{{new}}} nos seus modelos.')
        if self.on_rename:
            # The template open in the editor keeps its text in memory and saves it again on the
            # next keystroke: without this, the old name came back and its line vanished (3.12).
            self.on_rename(old, new)
        if changed:
            self.status.set(
                f'Agora ela se chama {{{new}}} ✓ (troquei também em {plural(changed, "modelo")}).'
            )
        self.fill_list(self.index)

    def delete(self) -> None:
        """Apagar (after asking): lines that used it are left out of new documents."""
        if self.index is None:
            return
        name = self.variables[self.index]['name']
        if not feedback.ask(
            self.app,
            'Apagar esta variável?',
            f'{{{name}}} vai sair das suas variáveis. Nos modelos que a usam, a linha com ela fica de fora '
            'dos próximos documentos. Os documentos que você já criou continuam iguais.',
            confirm='Apagar',
            danger=True,
        ):
            return
        removed = self.variables.pop(self.index)
        if not self.write(f'{{{name}}} apagada.'):
            self.variables.insert(self.index, removed)
            return
        self.fill_list(min(self.index, len(self.variables) - 1) if self.variables else None)

    def close(self) -> None:
        """Fechar (asking to save unsaved changes first)."""
        if self.dirty():
            answer = feedback.choose(
                self.app,
                'Guardar as mudanças?',
                'Você mudou esta variável e ainda não salvou.',
                [
                    ('Salvar', True, 'primary'),
                    ('Descartar', False, 'ghost'),
                    ('Continuar editando', None, 'ghost'),
                ],
                escape=None,
            )
            if answer is None:
                return
            if answer:
                self.save()
        self.window.destroy()
