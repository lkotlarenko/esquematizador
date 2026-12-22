"""Template-level actions: use, duplicate, rename, delete, share, starters, Ver no Word, close."""

from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

from receitas.documents.templates import (
    BUILTIN_NAME,
    TemplateError,
    clean_template,
)
from receitas.storage.files import safe_filename
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path
from receitas.ui import feedback, window_size
from receitas.ui.doc_preview import SAMPLES, sample_paragraphs
from receitas.ui.modal import run_modal
from receitas.ui.templates.base import EditorBase
from receitas.ui.tutorial import Tutorial


class EditorActions(EditorBase):
    """What the buttons and the "Mais opções" menu do."""

    def new_from_starter(self, key: str) -> None:
        if not self.flush():
            return
        try:
            data = self.library.create_from_starter(key)
        except (TemplateError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, TemplateError) else 'Não consegui criar o modelo.')
            return
        self.open_template(data['name'])
        self.status.set(f'Criei "{data["name"]}". Mude o que quiser e clique em "Usar este modelo".')

    def export_template(self, path: str | None = None) -> None:
        """Save this template as a file to send by e-mail or WhatsApp."""
        if not self.flush():
            return
        if path is None:
            path = (
                filedialog.asksaveasfilename(
                    parent=self.window,
                    title='Salvar o modelo para enviar',
                    initialfile=safe_filename(self.name) + '.json',
                    defaultextension='.json',
                    filetypes=[('Modelo do Esquematizador', '*.json')],
                )
                or None
            )
            self.grab()
        if not path:
            return
        try:
            self.library.export_to(self.name, Path(path))
        except (TemplateError, OSError) as exc:
            diagnostic(self.app.home, exc, 'exportar modelo')
            self.status.set('Não consegui salvar o arquivo do modelo. Escolha outra pasta e tente de novo.')
            return
        self.status.set(
            f'Pronto! O arquivo "{Path(path).name}" pode ser enviado para quem quiser usar este modelo.'
        )

    def import_template(self, path: str | None = None) -> None:
        """Add a template someone sent (the file saved by "Enviar para alguém…")."""
        if not self.flush():
            return
        if path is None:
            path = (
                filedialog.askopenfilename(
                    parent=self.window,
                    title='Abrir um modelo recebido',
                    filetypes=[('Modelo do Esquematizador', '*.json')],
                )
                or None
            )
            self.grab()
        if not path:
            return
        try:
            data = self.library.import_from(Path(path))
        except TemplateError as exc:
            self.status.set(str(exc))
            return
        except OSError as exc:
            diagnostic(self.app.home, exc, 'importar modelo')
            self.status.set('Não consegui abrir esse arquivo. Confira se ele terminou de baixar.')
            return
        conflicts = list(self.library.last_conflicts)
        if conflicts and self.ask_variables(conflicts):
            self.use_their_variables(conflicts)
        self.open_template(data['name'])
        self.variables_changed()  # new chips for the variables the template brought
        self.status.set(
            f'"{data["name"]}" foi adicionado aos seus modelos. Clique em "Usar este modelo" para usar.'
        )

    def ask_variables(self, conflicts: list[dict[str, Any]]) -> bool:
        """The template brought variables with names she already uses: keep hers, or take its words?"""
        names = ', '.join('{' + v['name'] + '}' for v in conflicts)
        return bool(
            feedback.choose(
                self.app,
                'O modelo traz variáveis com nomes que você já usa',
                f'{names}: o modelo recebido tem outras palavras nessas variáveis.\n\n'
                'Se ficar com as suas, o modelo usa as suas palavras. Se usar as do modelo, as suas '
                'variáveis com esses nomes mudam para as palavras dele (em todos os seus modelos).',
                [('Ficar com as minhas', False, 'primary'), ('Usar as do modelo', True, 'ghost')],
                escape=False,
            )
        )

    def use_their_variables(self, conflicts: list[dict[str, Any]]) -> None:
        """Replace her variables of those names with the template's words."""
        incoming = {v['name']: v for v in conflicts}
        try:
            mine = self.variables.load()
            self.variables.save([incoming.get(v['name'], v) for v in mine])
        except OSError as exc:
            diagnostic(self.app.home, exc, 'variáveis do modelo')

    # --- template actions -------------------------------------------------------------
    def use_template(self) -> None:
        if not self.flush():
            return
        self.app.set_active_template(self.name)
        self.refresh_templates()
        self.status.set(f'Pronto! Os próximos documentos vão usar "{self.name}".')
        if self.on_change:
            self.on_change()

    def duplicate(self) -> None:
        if not self.flush():
            return
        try:
            data = self.library.duplicate(self.name)
        except (TemplateError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, TemplateError) else 'Não consegui criar a cópia.')
            return
        self.open_template(data['name'])
        self.status.set(f'Criei "{data["name"]}". Agora é só mudar o que quiser.')

    def ask_name(
        self, title: str, initial: str, label: str = 'Nome do modelo', allow_empty: bool = False
    ) -> str | None:
        """Ask for a name; None when she cancels (an empty name only when ``allow_empty``)."""
        app, px = self.app, self.app.px
        w, outer, buttons = feedback._dialog(app, title)
        ttk.Label(outer, text=title, style='Section.TLabel').pack(anchor='w')
        ttk.Label(outer, text=label, style='TLabel', wraplength=px(420), justify='left').pack(
            anchor='w', pady=(px(10), px(4))
        )
        var = tk.StringVar(master=w, value=initial)
        entry = ttk.Entry(outer, textvariable=var, width=40)
        entry.pack(fill='x')
        result: dict[str, str | None] = {'value': None}

        def done(value: str | None) -> None:
            if value is not None and not value.strip() and not allow_empty:
                entry.focus_set()  # a name is needed here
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

    def rename(self) -> None:
        if self.readonly or not self.flush():
            return
        new = self.ask_name('Renomear modelo', self.name)
        if new is None or new.strip() == self.name:
            return
        old = self.name
        try:
            data = self.library.rename(old, new)
        except TemplateError as exc:
            self.status.set(str(exc))
            return
        except OSError as exc:
            diagnostic(self.app.home, exc, 'renomear modelo')
            self.status.set('Não consegui renomear o modelo.')
            return
        if self.app.settings.get('active_template', '').casefold() == old.casefold():
            self.app.set_active_template(data['name'])
            if self.on_change:
                self.on_change()
        self.open_template(data['name'])
        self.status.set('Nome trocado ✓')

    def delete(self) -> None:
        if self.readonly:
            return
        name = self.name
        confirmed = feedback.ask(
            self.app,
            f'Excluir o modelo "{name}"?',
            'Os documentos que você já criou continuam iguais. Só o modelo deixa de existir.',
            confirm='Excluir',
            cancel='Manter',
            danger=True,
        )
        if not confirmed:
            return
        if self._save_job is not None:
            self.window.after_cancel(self._save_job)
            self._save_job = None
        try:
            self.library.delete(name)
        except (TemplateError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, TemplateError) else 'Não consegui excluir o modelo.')
            return
        self.saved = True  # nothing left to keep: open_template below must not save it again
        if self.app.settings.get('active_template', '').casefold() == name.casefold():
            self.app.set_active_template(BUILTIN_NAME)
            if self.on_change:
                self.on_change()
        self.open_template(BUILTIN_NAME)
        self.status.set(f'"{name}" foi excluído.')

    def open_in_word(self) -> None:
        """Create a sample document with this template and open it in Word."""
        if getattr(self, 'opening_sample', False):
            return  # a double click opens one sample, not two
        self.opening_sample = True
        self.word_button.configure(state='disabled')

        def ready() -> None:
            self.opening_sample = False
            if self.window.winfo_exists():
                self.word_button.configure(state='normal')

        self.window.after(1500, ready)
        folder = Path(self.app.home) / SAMPLES
        try:
            data = clean_template(copy.deepcopy(self.data))
        except TemplateError as exc:
            self.status.set(str(exc))
            return
        try:
            folder.mkdir(parents=True, exist_ok=True)
            from receitas.documents.writer import build_document

            doc = build_document(sample_paragraphs(self.app, data, self.sample_values))
            for i in range(1, 30):
                path = folder / (f'Amostra - {data["name"]}' + (f' ({i})' if i > 1 else '') + '.docx')
                try:
                    doc.save(str(path))  # samples are ours; an older one may be replaced
                    break
                except PermissionError:
                    continue  # still open in Word
            else:
                raise PermissionError(path)
        except OSError as exc:
            diagnostic(self.app.home, exc, 'amostra do modelo')
            self.status.set(
                'Não consegui criar a amostra. Feche as amostras abertas no Word e tente de novo.'
            )
            return
        self.last_sample = path
        self.status.set('Abrindo a amostra no Word…')
        if not getattr(self.app, 'no_open', False):
            open_path(path)

    def close(self) -> None:
        if not self.flush():
            keep = feedback.choose(
                self.app,
                'O modelo ainda não foi guardado',
                self.status.get().removeprefix('Ainda não guardei: '),
                [('Voltar e arrumar', True, 'primary'), ('Fechar sem guardar', False, 'ghost')],
                icon='alert',
                escape=True,
            )
            if keep:
                return
        self.stop_timers()
        if self.window.winfo_exists():
            self.remember_size()
            self.window.grab_release()
            self.window.destroy()
        if self.parent is not self.app.root and self.parent.winfo_exists():
            try:
                self.parent.grab_set()
            except tk.TclError:
                pass

    def remember_size(self) -> None:
        """Keep the window's size and place (or that it was maximised) for the next time."""
        geometry = window_size.current(self.window)
        if not geometry or geometry == self.app.settings.get('template_editor_geometry'):
            return
        self.app.settings['template_editor_geometry'] = geometry
        try:
            self.app.store.save(self.app.settings, self.app.local_keys)
        except OSError:
            pass  # only a comfort: next time it opens at the usual size

    def stop_timers(self) -> None:
        """Cancel pending saves/previews and the tour before the window goes away."""
        for name in ('_save_job', '_preview_job'):
            job = getattr(self, name, None)
            if job is not None:
                try:
                    self.window.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, name, None)
        if getattr(self, 'tutorial', None) is not None:
            self.tutorial.close()

    def start_tutorial(self, first: bool = False) -> Any:
        """Como montar e editar seus modelos (offered by itself the first time)."""
        if getattr(self, 'tutorial', None) is not None:
            self.tutorial.close()
        if self.window.winfo_exists():
            self.tutorial = Tutorial(self, first=first)
        return self.tutorial
