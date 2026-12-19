"""The review panel: open a recipe, edit and approve its ingredients, previews and the video."""

import copy
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk
from typing import Any

from receitas.documents.pdf import save_pdf
from receitas.documents.template import render
from receitas.documents.updater import snapshot
from receitas.documents.variables import VariableLibrary, tokens_in
from receitas.domain.review import card_state, needs_warning
from receitas.domain.text import plural
from receitas.errors import (
    RETRY,
    AppError,
)
from receitas.storage.recovery import diagnostic
from receitas.system import printing
from receitas.system.desktop import open_path, print_file
from receitas.ui import feedback, present, window_size
from receitas.ui.background import run_in_background
from receitas.ui.doc_preview import DocPreview
from receitas.ui.print_window import ask_print
from receitas.ui.redraw import batched
from receitas.ui.state import AppBase, Row, window


def preview_values(
    library: VariableLibrary, row: Row, template: dict[str, Any]
) -> tuple[dict[str, str], bool]:
    """The words of her variables for a recipe's preview, and whether they are only an example.

    A recipe with a document shows the words that document really got (remembered when it was
    made); otherwise each variable shows one example, and the preview says so when that matters.
    """
    values = library.sample()
    saved = row.get('variable_values')
    if row.get('file') and isinstance(saved, dict):
        values.update({k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, str)})
        return values, False
    used = {t for sec in template.get('sections', []) for t in tokens_in(str(sec.get('text', '')))}
    varied = any(
        '{' + v['name'] + '}' in used and len([o for o in v['options'] if o.strip()]) > 1
        for v in library.load()
    )
    return values, varied


class ReviewMixin(AppBase):
    """The review panel: open a recipe, edit, approve, previews, the video; mixed into ``App``."""

    def copy_ingredients(self) -> None:
        r = self.get()
        if self.busy or not r:
            return
        value = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not value:
            self.toast('Ainda não há ingredientes para copiar.', 'info')
            return
        # Keep the warning when copying an unapproved, uncertain ingredient list.
        if self.editor_dirty or r.get('document_dirty') or needs_warning(r):
            value = 'CONFERIR LISTA:\n' + value
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.toast('Ingredientes copiados ♡')

    def listen_again(self) -> None:
        """Tentar ouvir de novo: only this recipe, right now (YouTube gets a fresh chance)."""
        r = self.get()
        if r is None:
            return
        if self.busy:
            self.toast('Espere a busca que está rodando terminar e tente de novo.', 'info')
            return
        self.retry(r['id'], confirm=False)

    def type_ingredients(self) -> None:
        """Digitar ou colar ingredientes: straight into the list box, then Aprovar as usual."""
        if self.get() is None:
            return
        self.ingredients.focus_set()
        self.ingredients.mark_set('insert', 'end-1c')
        self.ingredients.see('insert')
        self.toast(
            'Escreva ou cole (Ctrl+V) os ingredientes, um por linha. Depois clique em Aprovar.', 'info'
        )

    def show_note(self) -> None:
        r = self.get()
        if not r:
            return
        if 'youtube_blocked' in r.get('issues', []) and not str(r.get('ingredients', '')).strip():
            self.explain_blocked([r['id']])
            return
        if r.get('error_kind') and r['status'] in ('error', 'save_error', 'upload_error'):
            error = AppError(r['error_kind'], detail=r.get('error_detail', ''))
            feedback.show_error(window(self), error, actions=self.error_actions(r))
            return
        state = card_state(r)
        details = [part.strip() for part in (r.get('note') or '').split('|') if part.strip()]
        message = state.explanation
        if details:
            message += '\n\n' + '\n'.join('• ' + part for part in details[:6])
        self.inform('Sobre esta receita', message, icon='eye' if state.kind != 'attention' else 'alert')

    def show_original(self) -> None:
        r = self.get()
        if not r:
            return
        w = tk.Toplevel(self.root)
        w.title('Descrição completa do vídeo')
        present.prepare(self, w)  # out of sight until it is complete
        window_size.centre(w, self.root, self.px(700), self.px(520))
        w.configure(bg=self.colors['bg'])
        frame = tk.Frame(w, bg=self.colors['bg'], padx=self.px(18), pady=self.px(18))
        frame.pack(fill='both', expand=True)
        holder = tk.Frame(frame, bg=self.colors['surface'])
        holder.pack(fill='both', expand=True)
        t = self.textbox(holder, readonly=True)
        t.insert('1.0', r['description'])
        t.configure(state='disabled')
        present.present(self, w)

    def next_review(self) -> None:
        if self.busy:
            return
        self.dismiss_summary()
        ids = [
            r['id']
            for r in self.rows
            if (not r.get('approved') and not r.get('file'))
            or r.get('export_warning')
            or r.get('document_dirty')
            or r.get('remote_update_required')
        ]
        if not ids:
            self.toast('Nenhuma receita esperando por você ♡', 'info')
            return
        target = ids[(ids.index(self.current) + 1) % len(ids)] if self.current in ids else ids[0]
        self.recipes.selection_set(target)
        self.recipes.see(target)

    def open_document(self) -> None:
        r = self.get()
        if not r or not r.get('file'):
            return
        try:
            if not Path(r['file']).is_file():
                raise FileNotFoundError(r['file'])
            open_path(r['file'])
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir documento')
            feedback.show_error(window(self), 'file_missing', actions=self.error_actions(r))

    def print_document(self, vid: str | None = None) -> None:
        """Imprimir, choosing the printer and the copies: Word's own print window on Windows; the
        app's small window on macOS and Linux; else the document opens to print it from there."""
        r = self.get(vid)
        if not r or not r.get('file'):
            return
        doc = Path(r['file'])
        if not doc.is_file():
            feedback.show_error(window(self), 'file_missing', actions=self.error_actions(r))
            return

        def failed(error: BaseException) -> None:
            if not isinstance(error, AppError):
                diagnostic(self.home, error, 'imprimir')
            feedback.show_error(window(self), 'print_failed', actions=self.error_actions(r))

        if printing.uses_word():
            self.toast('Abrindo a janela de impressão do Word…', 'info')

            def after_word(shown: Any, error: BaseException | None) -> None:
                if error is not None:
                    failed(error)
                elif not shown:  # no Word: Windows sends it to the default printer
                    try:
                        print_file(str(doc))
                        self.toast('Mandei para a impressora padrão ✓', 'info')
                    except OSError as exc:
                        failed(exc)

            run_in_background(window(self), lambda: printing.print_with_word(doc), after_word)
            return
        names, default = printing.printers() if printing.can_print_here() else ([], None)
        if not names:
            try:
                open_path(doc)
            except OSError as exc:
                failed(exc)
                return
            self.toast('Abri o documento: use Arquivo → Imprimir (ou Ctrl+P / ⌘P).', 'info', duration=10000)
            return
        choice = ask_print(window(self), names, default)
        if choice is None:
            return
        printer, copies = choice
        self.toast('Preparando para imprimir…', 'info')

        def after_print(_value: Any, error: BaseException | None) -> None:
            if error is not None:
                failed(error)
            else:
                self.toast(
                    f'Mandei {plural(copies, "cópia")} para a impressora{f" {printer}" if printer else ""} ✓',
                    'info',
                )

        run_in_background(window(self), lambda: printing.print_document(doc, printer, copies), after_print)

    def mark_dirty(self, *_: object) -> None:
        if self.current and not self.loading_editor and not self.busy:
            self.editor_dirty = True
            r = self.get()
            if r and (r['channel'] or r.get('file')):
                self.reviewbtn.configure(state='normal')

    def on_edit(self, *_: object) -> None:
        if self.ingredients.edit_modified():
            self.mark_dirty()
            self.ingredients.edit_modified(False)

    def check_edits(self) -> bool:
        if not self.editor_dirty:
            return True
        answer = feedback.choose(
            window(self),
            'Guardar suas correções?',
            'Você mudou esta receita e ainda não salvou.',
            [
                ('Salvar', True, 'primary'),
                ('Descartar', False, 'ghost'),
                ('Continuar editando', None, 'ghost'),
            ],
            escape=None,
        )
        if answer is None:
            return False
        if answer:
            return self.save_review()
        self.load_editor(self.current)
        return True

    def select_row(self, vid: str | None = None) -> None:
        if vid == self.current:
            self.update_view()
            return
        if not self.check_edits():
            if self.current:
                self.recipes._mark(self.current)
            return
        # The panel's texts, notice and buttons change together, in one repaint on Windows.
        opens = self.current is None or vid is None
        with batched(self.content if opens else self.review_panel):
            self.load_editor(vid)
            self.update_view()

    def load_editor(self, vid: str | None) -> None:
        self.loading_editor = True
        self.current = vid
        r = self.get()
        self.name.set(r['name'] if r else '')
        self.channel.set((r['channel'] or 'Canal ainda não consultado') if r else '')
        if r:
            self.update_notebox(r)
        self.ingredients.configure(state='normal')
        self.ingredients.delete('1.0', 'end')
        self.ingredients.insert('1.0', r['ingredients'] if r else '')
        self.ingredients.edit_modified(False)
        self.source.configure(state='normal')
        self.source.delete('1.0', 'end')
        evidence: set[int] = set()
        if r:
            evidence = {x['line'] for x in r['evidence']}
            transcript = r.get('source_kind') == 'transcript'
            self.source_title.set('O que foi falado no vídeo' if transcript else 'Descrição do vídeo')
            self.source.insert('1.0', r.get('transcript', '') if transcript else r['description'])
            for i in evidence:
                self.source.tag_add('evidence', f'{i}.0', f'{i}.end +1c')
        if r and evidence:
            self.source.see(f'{min(evidence)}.0')
        elif r:
            self.source.yview_moveto(0)
        self.source.configure(state='disabled')
        self.ingredients.edit_reset()
        self.ingredients.edit_modified(False)
        self.editor_dirty = False
        self.loading_editor = False
        if self.busy:
            self.ingredients.configure(state='disabled')
            self.videobtn.configure(state='normal' if r else 'disabled')
        else:
            self.update_controls()

    # --- reviewing ---------------------------------------------------------------
    def save_review(self) -> bool:
        r = self.get()
        if not r or self.busy:
            return False
        name = self.name.get().strip()
        ing = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not name:
            self.inform(
                'Falta o nome da receita', 'Escreva o nome da receita no campo de cima antes de salvar.'
            )
            return False
        previous = copy.deepcopy(r)
        if name != r['name'] or ing != r['ingredients']:
            if r.get('file'):
                if name != r['name']:
                    self.inform(
                        'O nome já está no documento',
                        'Esta receita já tem documento criado, então o nome não pode mudar aqui. Se precisar, renomeie o arquivo no Word.',
                    )
                    return False
                if 'document_ingredients' not in r:
                    r.update(snapshot(r))
                r.update(
                    ingredients=ing,
                    approved=False,
                    document_dirty=(ing != r['document_ingredients']),
                    extraction_status='review',
                    note='Você mudou a lista. Clique em Atualizar documento para levar a mudança ao Word.',
                )
                if not r['document_dirty']:
                    r['approved'] = r.get('document_approved', False)
                    r['extraction_status'] = r.get(
                        'document_extraction_status', 'review' if r.get('export_warning') else 'grounded'
                    )
                    r['note'] = 'A lista voltou a ser igual à do documento.'
            else:
                r.update(
                    name=name,
                    ingredients=ing,
                    approved=False,
                    status='review',
                    extraction_status='review',
                    export_warning=False,
                    note='Você editou a lista ou o nome. Confira no vídeo antes de aprovar.',
                )
        try:
            self.persist()
        except OSError as exc:
            r.clear()
            r.update(previous)
            diagnostic(self.home, exc, 'salvar revisão')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return False
        self.editor_dirty = False
        self.refresh()
        self.update_notebox(r)
        return True

    def approve(self) -> None:
        r = self.get()
        if r and r.get('file'):
            self.update_document()
            return
        if not self.save_review():
            return
        r = self.get()
        if r is None:
            return
        if not r['channel'] or not r['ingredients'].strip():
            self.inform(
                'Ainda falta um pedacinho',
                'Busque os dados do vídeo e escreva os ingredientes antes de aprovar.',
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
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.refresh()
        self.update_notebox(r)
        order = list(self.recipes.get_children())
        idx = order.index(r['id'])
        next_id = next(
            (x for x in order[idx + 1 :] + order[:idx] if self.waits_for_review(self.get(x))), None
        )
        vid = r['id']

        def undo() -> None:
            self.undo_approvals({vid: previous})

        if next_id:
            self.toast('Aprovada ✓ Indo para a próxima.', 'success', action=undo, action_label='Desfazer')
            self.recipes.selection_set(next_id)
            self.recipes.see(next_id)
        else:
            ready = len(self.exportable())
            self.toast(
                f'Tudo conferido ✓ Clique em Criar documentos ({ready}).' if ready else 'Aprovada ✓',
                'success',
                action=undo,
                action_label='Desfazer',
            )

    @staticmethod
    def waits_for_review(r: Row | None) -> bool:
        """Not approved yet and either flagged or still without a document (and already read)."""
        if r is None or r['approved']:
            return False
        return bool(r.get('export_warning')) or (
            not r.get('file') and r['status'] not in ('pending', 'processing')
        )

    def confirm_remote(self) -> None:
        r = self.get()
        if self.busy or not r or not r.get('remote_update_required'):
            return
        if not feedback.ask(
            window(self),
            'Cópia do Google Drive',
            'Você já atualizou a lista na cópia do Google Drive? Isso só tira o lembrete; nenhum arquivo é alterado.',
            confirm='Já atualizei',
        ):
            return
        previous = copy.deepcopy(r)
        r['remote_update_required'] = False
        try:
            self.persist()
        except OSError as exc:
            r.update(previous)
            diagnostic(self.home, exc, 'conferir cópia')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.refresh()
        self.update_notebox(r)

    def video(self, vid: str | None = None) -> None:
        r = self.get(vid)
        if r and r['id']:
            self.open_link('https://www.youtube.com/watch?v=' + r['id'])

    def preview(self) -> None:
        r = self.get()
        if not r:
            return
        draft = dict(r, name=self.name.get(), ingredients=self.ingredients.get('1.0', 'end-1c'))
        if self.editor_dirty:
            draft.update(approved=False, extraction_status='review')
        w = tk.Toplevel(self.root)
        w.title('Prévia do documento')
        present.prepare(self, w)  # out of sight until it is complete
        window_size.centre(w, self.root, self.px(700), self.px(680))
        w.configure(bg=self.colors['bg'])
        frame = tk.Frame(w, bg=self.colors['bg'], padx=self.px(18), pady=self.px(18))
        frame.pack(fill='both', expand=True)
        template = self.active_template()
        head = tk.Frame(frame, bg=self.colors['bg'])
        head.pack(fill='x', pady=(0, self.px(10)))
        ttk.Label(head, text=f'Modelo: {template["name"]}', style='Sub.TLabel').pack(side='left')

        def change_template() -> None:
            w.destroy()
            self.template_editor()

        ttk.Button(head, text='Mudar modelo…', style='Ghost.TButton', command=change_template).pack(
            side='right'
        )
        values, example = preview_values(VariableLibrary(self.home), r, template)
        if example:
            ttk.Label(
                frame,
                text='As suas variáveis aparecem aqui com um exemplo: cada documento escolhe as suas palavras.',
                style='Sub.TLabel',
                wraplength=self.px(640),
                justify='left',
            ).pack(anchor='w', pady=(0, self.px(8)))
        page = DocPreview(window(self), frame)
        page.show(
            render(
                draft,
                template,
                self.iso,
                warning=(
                    draft.get('export_warning', False)
                    or (self.settings['auto_generate'] and needs_warning(draft))
                ),
                author=self.settings['author'],
                brand=self.settings,
                variables=values,
            )
        )
        self.preview_page = page
        present.present(self, w)

    def save_pdf(self, vid: str | None = None, convert: Callable[[Path], Path] | None = None) -> None:
        """⋯ → "Salvar esta receita em PDF": made next to the document, by Word or LibreOffice."""
        r = self.get(vid)
        if not r or not r.get('file'):
            return
        convert = convert or save_pdf
        make = convert
        self.toast('Criando o PDF… pode levar alguns segundos.', 'info')
        source = r['file']

        def done(value: Any, error: BaseException | None) -> None:
            if error is not None:
                if not isinstance(error, AppError):
                    diagnostic(self.home, error, 'pdf')
                    error = AppError('pdf_failed', detail=type(error).__name__)
                feedback.show_error(
                    window(self), error, actions={RETRY: lambda: self.save_pdf(r['id'], make)}
                )
            else:
                self.last_pdf = value
                self.toast('PDF criado ✓', action=lambda: open_path(value), action_label='Abrir')

        run_in_background(window(self), lambda: make(Path(source)), done)
