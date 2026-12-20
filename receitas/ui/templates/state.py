"""The template being edited: its parts, edits, undo/redo, saving and the live preview."""

from __future__ import annotations

import copy
import re
import time
import tkinter as tk
from difflib import get_close_matches
from tkinter import ttk
from typing import Any

from receitas.documents.casing import close_tag, open_tag, strip_tags, tag_mode
from receitas.documents.templates import (
    BUILTIN_NAME,
    KINDS,
    MAX_SECTION_TITLE,
    MAX_SECTIONS,
    WILDCARD_NAMES,
    TemplateError,
    default_template,
    is_builtin,
    problems,
    section,
)
from receitas.documents.variables import RESERVED, TOKEN, missing, rename_in_text, tokens_in
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.doc_preview import sample_paragraphs
from receitas.ui.redraw import batched
from receitas.ui.templates.base import EditorBase, Template


def section_title(sec: dict[str, Any]) -> str:
    """How a section is named in the editor's list: the name she gave it, or its kind and the start
    of its text."""
    if str(sec.get('title', '')).strip():
        return str(sec['title']).strip()
    label = KINDS[sec['kind']][0]
    first = next(
        (strip_tags(line).strip() for line in sec['text'].split('\n') if strip_tags(line).strip()), ''
    )
    if not first:
        return label
    if len(first) > 34:
        first = first[:33] + '…'
    return f'{label} · {first}'


class EditorState(EditorBase):
    """Reading and changing the open template."""

    # --- state ------------------------------------------------------------------------
    @property
    def readonly(self) -> bool:
        return is_builtin(self.name or BUILTIN_NAME)

    def refresh_templates(self) -> None:
        active = self.app.settings.get('active_template', BUILTIN_NAME)
        self.names = self.library.names()
        self.template_picker.configure(values=self.names)
        if self.name in self.names:
            self.template_var.set(self.name)
        in_use = (self.name or '').casefold() == active.casefold()
        self.in_use_note.configure(text='' if in_use else f'(em uso: {active})')
        self.use_button.configure(
            text='Em uso nos documentos ✓' if in_use else 'Usar este modelo',
            state='disabled' if in_use else 'normal',
        )
        state = 'disabled' if self.readonly else 'normal'
        for index in (0, 1):  # Renomear, Excluir
            self.more_menu.entryconfigure(index, state=state)

    def open_template(self, name: str) -> None:
        self.flush()
        try:
            self.data = self.library.get(name)
        except TemplateError:
            self.data = default_template()
        self.name = self.data['name']
        self.selected = 0
        self.saved = True
        self.history, self.future = [], []
        self.snapshot = copy.deepcopy(self.data)
        self.last_change = 0.0
        self.status.set('')
        self.show_saving('saved')
        with batched(self.window):  # the whole window changes: one repaint on Windows
            self.refresh_templates()
            self.refresh_sections()
            self.show_section()
            self.refresh_preview()
            self.refresh_history_buttons()

    def refresh_sections(self) -> None:
        lb = self.section_list
        # The rows on screen are reused: only names that changed are redrawn.
        lb.set_items([f'{i}. {section_title(sec)}' for i, sec in enumerate(self.data['sections'], 1)])
        if self.data['sections']:
            self.selected = max(0, min(self.selected, len(self.data['sections']) - 1))
            lb.selection_set(self.selected)
            lb.see(self.selected)
        self.refresh_section_buttons()

    def refresh_section_buttons(self) -> None:
        """Subir / Descer / Remover / Adicionar, enabled for the part chosen now."""
        ro = self.readonly
        count = len(self.data['sections'])
        states = (
            (self.up_button, ro or self.selected == 0),
            (self.down_button, ro or self.selected >= count - 1),
            (self.remove_button, ro or count <= 1),
            (self.add_button, ro or count >= MAX_SECTIONS),
            # The list of ingredients appears once in a document: its part isn't copied.
            (
                self.copy_part_button,
                ro
                or count >= MAX_SECTIONS
                or '{ingredientes}' in self.data['sections'][self.selected]['text'],
            ),
        )
        for button, off in states:
            set_state(button, 'disabled' if off else 'normal')

    def show_section(self) -> None:
        self.loading = True
        sec = self.data['sections'][self.selected]
        self.editor_title.set(f'Parte: {KINDS[sec["kind"]][0]}')
        self.look_title.set(f'Aparência: {KINDS[sec["kind"]][0]}')
        t = self.section_text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert('1.0', sec['text'])
        self.highlight_text()
        t.edit_reset()
        t.edit_modified(False)
        self.fill_look(states=False)
        ro = self.readonly
        look = (ro, getattr(self.app, '_theme_generation', 0))
        if look != getattr(self, '_shown_look', None):
            # Read-only or not (and the colours) only change with the template or the theme.
            self._shown_look = look
            if ro:
                self.readonly_note.pack(fill='x', pady=(0, self.app.px(10)), before=self.editor_heading)
            else:
                self.readonly_note.pack_forget()
            t.configure(state='disabled' if ro else 'normal')
            if ro:
                t.configure(bg=self.app.colors['surface_alt'])
            else:
                self.app.apply_text_style(t)
            self.fill_look()
            for b in self.chips:
                set_state(b, 'disabled' if ro else 'normal')
        else:
            t.configure(state='disabled' if ro else 'normal')
        self.loading = False

    def fill_look(self, states: bool = True) -> None:
        """Aparência's fields for the part chosen now (nothing to do before that tab is built)."""
        style = self.data['sections'][self.selected]['style']
        loading, self.loading = self.loading, True
        # Only controls whose value differs are touched: every change redraws a control.
        if getattr(self, 'swatches', None) is not None:
            if self.swatches.value != style['color']:
                self.swatches.set(style['color'])
            self.swatches.set_enabled(not self.readonly)
        for key, (var, _, to_label) in self.look_vars.items():
            value = style.get(key, False)  # 'divider' is only saved when it is on
            shown = value if to_label is None else to_label.get(value, str(value))
            if var.get() != shown:
                var.set(shown)
        for key, var in self.look_options.items():
            if var.get() != self.data['options'][key]:
                var.set(self.data['options'][key])
        if states:
            for widget in self.style_widgets:
                usable = 'readonly' if isinstance(widget, ttk.Combobox) else 'normal'
                set_state(widget, 'disabled' if self.readonly else usable)
        self.loading = loading

    def variable_renamed(self, old: str, new: str) -> None:
        """Minhas variáveis renamed ``{old}``: use ``{new}`` in the open template, its undo steps too."""
        if self.readonly:
            return
        for data in (self.data, self.snapshot, *self.history, *self.future):
            for sec in data['sections']:
                sec['text'] = rename_in_text(sec['text'], old, new)
        self.refresh_sections()
        self.show_section()
        self.schedule_preview()

    # --- events ----------------------------------------------------------------------
    def template_clicked(self, _event: object = None) -> None:
        name = self.template_var.get()
        if name in self.names and name != self.name:
            self.open_template(name)
            if self.name != name:  # could not leave the current one (it has a problem)
                self.template_var.set(self.name)

    def section_clicked(self, _event: object = None) -> None:
        sel = self.section_list.curselection()
        if sel and sel[0] != self.selected:
            self.selected = sel[0]
            # The list already shows the new choice: only the buttons and the part's fields change.
            self.section_list.see(self.selected)
            with batched(self.window):  # the part's fields change together: one repaint on Windows
                self.refresh_section_buttons()
                self.show_section()

    def text_changed(self, _event: object = None) -> None:
        t = self.section_text
        if not t.edit_modified():
            return
        t.edit_modified(False)
        if self.loading or self.readonly:
            return
        self.data['sections'][self.selected]['text'] = t.get('1.0', 'end-1c')
        self.highlight_text()
        self.section_list.set_item(
            self.selected, f'{self.selected + 1}. {section_title(self.data["sections"][self.selected])}'
        )
        self.changed(coalesce=True)

    def style_changed(self) -> None:
        if self.loading or self.readonly:
            return
        style = self.data['sections'][self.selected]['style']
        for key, (var, to_value, _) in self.vars.items():
            style[key] = bool(var.get()) if to_value is None else to_value.get(var.get(), style.get(key))
        if not style.get('divider'):
            style.pop('divider', None)  # templates without the line stay exactly as they were
        style['color'] = self.swatches.value
        self.changed()

    def options_changed(self) -> None:
        if self.loading or self.readonly:
            return
        for key, var in self.option_vars.items():
            self.data['options'][key] = bool(var.get())
        self.changed()

    def insert_wildcard(self, wildcard: str) -> None:
        if self.readonly:
            return
        t = self.section_text
        if wildcard in ('{ingredientes}', '{preparo}'):
            # These stand alone on their line.
            line = t.get('insert linestart', 'insert lineend')
            if line.strip():
                t.mark_set('insert', 'insert lineend')
                wildcard = '\n' + wildcard
        t.insert('insert', wildcard)
        t.focus_set()

    def wrap_case(self, mode: str) -> None:
        """Put a case tag around the selected text (or an empty pair with the cursor inside)."""
        if self.readonly:
            return
        t = self.section_text
        opening, closing = open_tag(mode), close_tag(mode)
        try:
            first, last = t.index('sel.first'), t.index('sel.last')
        except tk.TclError:
            t.insert('insert', opening + closing)
            t.mark_set('insert', f'insert - {len(closing)}c')
        else:
            t.insert(last, closing)
            t.insert(first, opening)
            t.tag_remove('sel', '1.0', 'end')
        t.focus_set()

    def highlight_text(self) -> None:
        """Colour the words in braces so they read as "special", not as typos: the built-in ones and
        her variables in the accent colour, case tags softly, and a name that isn't a variable (a
        typo, or one she deleted) in amber, with the note under the editor saying why."""
        t = self.section_text
        c = self.app.colors
        t.tag_configure('wildcard', foreground=c['accent'])
        t.tag_configure('casetag', foreground=c['muted'], background=c['pale'])
        t.tag_configure('unknown', foreground=c['look_ink'], background=c['look_bg'], underline=True)
        for tag in ('wildcard', 'casetag', 'unknown'):
            t.tag_remove(tag, '1.0', 'end')
        text = t.get('1.0', 'end-1c')
        mine = {'{' + n + '}' for n in self.variables.names()}
        for match in re.finditer(r'\{/?[^{}\n]{1,30}\}', text):
            word = match.group()
            name = word.strip('{}/')
            if word in WILDCARD_NAMES or word in mine:
                kind = 'wildcard'
            elif tag_mode(name):
                kind = 'casetag'
            elif TOKEN.fullmatch(word) and name not in RESERVED:
                kind = 'unknown'
            else:
                continue
            t.tag_add(kind, f'1.0+{match.start()}c', f'1.0+{match.end()}c')

    def move(self, step: int, coalesce: bool = False) -> None:
        i, j = self.selected, self.selected + step
        sections = self.data['sections']
        if self.readonly or not 0 <= j < len(sections):
            return
        sections[i], sections[j] = sections[j], sections[i]
        self.selected = j
        self.refresh_sections()
        self.changed(coalesce=coalesce)

    def add(self, kind: str) -> None:
        if self.readonly or len(self.data['sections']) >= MAX_SECTIONS:
            return
        self.data['sections'].insert(self.selected + 1, section(kind, self.data))
        self.selected += 1
        self.refresh_sections()
        self.show_section()
        self.changed()
        self.section_text.focus_set()

    def remove(self) -> None:
        sections = self.data['sections']
        if self.readonly or len(sections) <= 1:
            return
        if '{ingredientes}' in sections[self.selected]['text'] and not feedback.ask(
            self.app,
            'Remover a seção dos ingredientes?',
            'Sem ela, a lista de ingredientes não aparece no documento e o modelo não pode ser usado '
            'até você colocar {ingredientes} em outra seção.',
            confirm='Remover',
            cancel='Manter',
            danger=True,
        ):
            return
        del sections[self.selected]
        self.refresh_sections()
        self.show_section()
        self.changed()

    def drag_to(self, target: int) -> None:
        if self.readonly:
            return
        while target != self.selected and 0 <= target < len(self.data['sections']):
            self.move(1 if target > self.selected else -1, coalesce=True)

    def changed(self, coalesce: bool = False) -> None:
        """Record an edit: undo history, preview, and a save half a second later."""
        now = time.monotonic()
        # Typing or dragging in quick succession is one step for "Desfazer".
        if not (coalesce and now - self.last_change < 1.5 and self.history):
            self.history.append(self.snapshot)
            del self.history[:-50]
        self.last_change = now if coalesce else 0.0
        self.snapshot = copy.deepcopy(self.data)
        self.future = []
        self.refresh_history_buttons()
        self.saved = False
        self.schedule_preview()
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
        self._save_job = self.window.after(500, self.save)
        self.show_saving('saving')
        notes = self.notes()
        self.status.set(notes[0] if notes else '')

    def show_saving(self, state: str) -> None:
        """The badge at the top: Salvando… / Alterações salvas ✓ / Ainda não foi salvo."""
        badge = getattr(self, 'save_badge', None)
        if badge is None:
            return
        if self.readonly:
            if badge.winfo_manager():
                badge.pack_forget()
            return
        if not badge.winfo_manager():
            badge.pack(side='right', anchor='n', padx=(0, self.app.px(10)), before=self.tutorial_button)
        tone, text = {
            'saving': ('Queued', 'Salvando…'),
            'saved': ('Ready', 'Alterações salvas ✓'),
            'failed': ('Attention', 'Ainda não foi salvo'),
        }[state]
        badge.configure(style=f'{tone}.TFrame')
        self.save_label.configure(style=f'{tone}.TLabel')
        self.save_text.set(text)

    def duplicate_section(self) -> None:
        """Duplicar parte: the same text and look, right below (its own name gets "(cópia)")."""
        sections = self.data['sections']
        if self.readonly or len(sections) >= MAX_SECTIONS:
            return
        sec = sections[self.selected]
        if '{ingredientes}' in sec['text']:
            return
        copy_of = copy.deepcopy(sec)
        if sec.get('title'):
            copy_of['title'] = (str(sec['title']) + ' (cópia)')[:MAX_SECTION_TITLE]
        sections.insert(self.selected + 1, copy_of)
        self.selected += 1
        self.refresh_sections()
        self.show_section()
        self.changed()

    def rename_section(self) -> None:
        """Renomear parte: her own name for it in this list (the document doesn't change)."""
        if self.readonly or not self.data.get('sections'):
            return
        sec = self.data['sections'][self.selected]
        name = self.ask_name(
            'Renomear esta parte',
            str(sec.get('title', '')) or section_title(sec),
            label='Nome da parte (aparece só aqui na lista; deixe em branco para voltar ao nome automático)',
            allow_empty=True,
        )
        if name is None:
            return
        name = ' '.join(name.split())[:MAX_SECTION_TITLE]
        automatic = section_title({**sec, 'title': ''})
        if name and name != automatic:
            sec['title'] = name
        else:
            sec.pop('title', None)
        self.refresh_sections()
        self.changed()

    def notes(self) -> list[str]:
        """Friendly warnings about the template: variables she deleted or renamed, and names in
        braces that aren't variables (they would be printed exactly as typed)."""
        retired = self.variables.retired()
        gone = missing(self.data, retired)
        extra = [
            f'{word} não existe mais em Minhas variáveis: a linha com ela fica de fora dos documentos.'
            for word in gone
        ]
        mine = self.variables.names()
        known = set(mine) | set(retired)
        seen: list[str] = []
        for sec in self.data['sections']:
            for word in tokens_in(str(sec['text'])):
                name = word.strip('{}')
                if name in known or word in seen or tag_mode(name):
                    continue  # a case tag written in small letters ({minusculas}) is fine too
                seen.append(word)
                close = get_close_matches(
                    name, mine + [w.strip('{}') for w in WILDCARD_NAMES], n=1, cutoff=0.7
                )
                extra.append(
                    f'{word} não é uma das suas variáveis: vai aparecer escrito assim no documento.'
                    + (
                        f' Você quis dizer {{{close[0]}}}?'
                        if close
                        else ' Crie em Minhas variáveis, se quiser.'
                    )
                )
        return problems(self.data) + extra

    def refresh_history_buttons(self) -> None:
        ro = self.readonly
        self.undo_button.configure(state='disabled' if ro or not self.history else 'normal')
        self.redo_button.configure(state='disabled' if ro or not self.future else 'normal')

    def restore(self, data: Template) -> None:
        self.data = data
        self.snapshot = copy.deepcopy(data)
        self.last_change = 0.0
        self.selected = min(self.selected, len(data['sections']) - 1)
        self.refresh_sections()
        self.show_section()
        self.refresh_history_buttons()
        self.saved = False
        self.schedule_preview()
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
        self._save_job = self.window.after(500, self.save)

    def undo(self, _event: object = None) -> str:
        if self.readonly or not self.history:
            return 'break'
        self.future.append(copy.deepcopy(self.data))
        self.restore(self.history.pop())
        self.status.set('Desfeito.')
        return 'break'

    def redo(self, _event: object = None) -> str:
        if self.readonly or not self.future:
            return 'break'
        self.history.append(copy.deepcopy(self.data))
        self.restore(self.future.pop())
        self.status.set('Refeito.')
        return 'break'

    def schedule_preview(self) -> None:
        if self._preview_job is not None:
            self.window.after_cancel(self._preview_job)
        self._preview_job = self.window.after(120, self.refresh_preview)

    def refresh_preview(self) -> None:
        self._preview_job = None
        self.preview.show(sample_paragraphs(self.app, self.data, self.sample_values))

    def save(self) -> bool:
        """Store the template being edited. Returns False if it cannot be stored yet."""
        self._save_job = None
        if self.readonly or self.saved:
            return True
        try:
            self.data = self.library.save(self.data, old_name=self.name)
        except TemplateError as exc:
            self.status.set('Ainda não guardei: ' + str(exc))
            self.show_saving('failed')
            return False
        except OSError as exc:
            diagnostic(self.app.home, exc, 'modelo do documento')
            self.status.set('Não consegui guardar o modelo. Confira o espaço no disco e tente de novo.')
            self.show_saving('failed')
            return False
        self.saved = True
        self.show_saving('saved')
        notes = self.notes()
        self.status.set(notes[0] if notes else '')
        return True

    def flush(self) -> bool:
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
            self._save_job = None
        return self.save()


def set_state(widget: Any, state: str) -> None:
    """Enable or disable a control only when it changes (an unchanged one isn't redrawn)."""
    try:
        if str(widget.cget('state')) != state:
            widget.configure(state=state)
    except tk.TclError:
        pass
