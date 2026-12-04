"""Minhas variáveis: a small window to create, change, rename and delete her own variables.

Each variable becomes a chip in the template editor (``{intro}``). Changes are saved when she
clicks **Salvar**; renaming also updates every template of hers that used the old name.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from receitas.documents.templates import TemplateLibrary, is_builtin
from receitas.documents.variables import (
    MAX_OPTIONS,
    MAX_VARIABLES,
    MODES,
    VariableError,
    VariableLibrary,
    check_name,
    nesting_notes,
    rename_in_text,
    usable,
)
from receitas.domain.text import plural
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.modal import run_modal
from receitas.ui.motion import fade_in
from receitas.ui.rowlist import RowList


def options_from_text(text: str) -> list[str]:
    """One option per line (empty lines ignored)."""
    return [line.strip() for line in text.split('\n') if line.strip()][:MAX_OPTIONS]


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
        fade_in(app, w)
        w.title('Minhas variáveis')
        w.configure(bg=app.colors['bg'])
        w.geometry(f'{min(px(760), w.winfo_screenwidth() - 40)}x{min(px(560), w.winfo_screenheight() - 80)}')
        w.minsize(min(px(520), w.winfo_screenwidth() - 20), min(px(420), w.winfo_screenheight() - 60))
        outer = ttk.Frame(w, padding=app.space('xl'))
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='Minhas variáveis', style='Title.TLabel').pack(anchor='w')
        intro = ttk.Label(
            outer,
            text='Palavras suas para os modelos, como {intro}. Com várias opções, o programa escolhe uma '
            'para cada receita; com uma só, ela aparece sempre igual. Uma opção pode usar as palavras mágicas e '
            'as suas outras variáveis, como "Olá! {saudacao} Hoje tem {receita}."',
            style='Sub.TLabel',
            justify='left',
        )
        intro.pack(anchor='w', fill='x', pady=(px(4), px(12)))
        outer.bind(
            '<Configure>', lambda e: intro.configure(wraplength=max(px(200), e.width - px(10))), add='+'
        )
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
        self.list.pack(fill='both', expand=True)
        self.list.bind('<<ListboxSelect>>', lambda e: self.choose(), add='+')
        ttk.Button(left, text='+ Nova variável', style='Card.TButton', command=self.new).pack(
            fill='x', pady=(px(8), 0)
        )
        right = self.form = app.card(body, 'Card.TFrame')
        right.grid(row=0, column=1, sticky='nsew')
        ttk.Label(right, text='Nome', style='CardSmall.TLabel').pack(anchor='w')
        self.name_text = tk.StringVar(master=w)
        ttk.Label(right, textvariable=self.name_text, style='CardTitle.TLabel').pack(anchor='w')
        ttk.Label(right, text='Opções (uma por linha)', style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(10), px(4))
        )
        holder = ttk.Frame(right, style='Surface.TFrame')
        holder.pack(fill='both', expand=True)
        self.options = app.textbox(holder, height=6)
        ttk.Label(right, text='Quando houver várias opções:', style='CardSmall.TLabel').pack(
            anchor='w', pady=(px(10), px(2))
        )
        self.mode = tk.StringVar(master=w, value='bag')
        for key, label in MODES:
            ttk.Radiobutton(right, text=label, variable=self.mode, value=key).pack(anchor='w')
        actions = ttk.Frame(right, style='Surface.TFrame')
        actions.pack(fill='x', pady=(px(12), 0))
        self.save_button = ttk.Button(actions, text='Salvar', style='CardPrimary.TButton', command=self.save)
        self.save_button.pack(side='left')
        self.rename_button = ttk.Button(actions, text='Renomear', style='Card.TButton', command=self.rename)
        self.rename_button.pack(side='left', padx=(px(8), 0))
        self.delete_button = ttk.Button(actions, text='Apagar', style='Card.TButton', command=self.delete)
        self.delete_button.pack(side='left', padx=(px(8), 0))
        w.bind('<Escape>', lambda e: self.close())
        w.protocol('WM_DELETE_WINDOW', self.close)
        self.fill_list(0 if self.variables else None)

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
        self.show_form()

    def show_form(self) -> None:
        """Fill the right side with the chosen variable (or explain how to start)."""
        has = self.index is not None and self.index < len(self.variables)
        state = 'normal' if has else 'disabled'
        for button in (self.save_button, self.rename_button, self.delete_button):
            button.configure(state=state)
        self.options.configure(state='normal')
        self.options.delete('1.0', 'end')
        if has:
            var = self.variables[self.index]  # type: ignore[index]
            self.name_text.set('{' + var['name'] + '}')
            self.options.insert('1.0', '\n'.join(var['options']))
            self.mode.set(var['mode'])
        else:
            self.name_text.set('Nenhuma variável ainda')
            self.options.configure(state='disabled')
            self.status.set('Clique em "+ Nova variável" para criar a primeira.')

    def dirty(self) -> bool:
        """True when the form differs from what is saved."""
        if self.index is None or self.index >= len(self.variables):
            return False
        var = self.variables[self.index]
        return options_from_text(self.options.get('1.0', 'end-1c')) != usable(var['options']) or (
            self.mode.get() != var['mode']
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
            self.options.focus_set()

    def save(self) -> None:
        """Salvar: the options and the way of choosing."""
        if self.index is None:
            return
        var = self.variables[self.index]
        var['options'] = options_from_text(self.options.get('1.0', 'end-1c'))
        var['mode'] = self.mode.get()
        if self.write(f'{{{var["name"]}}} guardada ✓'):
            self.fill_list(self.index)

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
