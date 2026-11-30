"""The review panel: open a recipe, edit and approve its ingredients, previews and the video."""

import copy
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk

from receitas.documents.pdf import save_pdf
from receitas.documents.template import render
from receitas.documents.updater import snapshot
from receitas.domain.review import card_state, needs_warning
from receitas.errors import (
    RETRY,
    AppError,
)
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path
from receitas.ui import feedback
from receitas.ui.doc_preview import DocPreview


class ReviewMixin:
    def copy_ingredients(self):
        if self.busy or not self.get():
            return
        value = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not value:
            self.toast('Ainda não há ingredientes para copiar.', 'info')
            return
        # Keep the warning when copying an unapproved, uncertain ingredient list.
        r = self.get()
        if self.editor_dirty or r.get('document_dirty') or needs_warning(r):
            value = 'CONFERIR LISTA:\n' + value
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.toast('Ingredientes copiados ♡')

    def show_note(self):
        r = self.get()
        if not r:
            return
        if r.get('error_kind') and r['status'] in ('error', 'save_error', 'upload_error'):
            error = AppError(r['error_kind'], detail=r.get('error_detail', ''))
            feedback.show_error(self, error, actions=self.error_actions(r))
            return
        state = card_state(r)
        details = [part.strip() for part in (r.get('note') or '').split('|') if part.strip()]
        message = state.explanation
        if details:
            message += '\n\n' + '\n'.join('• ' + part for part in details[:6])
        self.inform('Sobre esta receita', message, icon='eye' if state.kind != 'attention' else 'alert')

    def show_original(self):
        r = self.get()
        if not r:
            return
        w = tk.Toplevel(self.root)
        w.title('Descrição completa do vídeo')
        w.geometry(f'{self.px(700)}x{self.px(520)}')
        w.configure(bg=self.colors['bg'])
        frame = tk.Frame(w, bg=self.colors['bg'], padx=self.px(18), pady=self.px(18))
        frame.pack(fill='both', expand=True)
        holder = tk.Frame(frame, bg=self.colors['surface'])
        holder.pack(fill='both', expand=True)
        t = self.textbox(holder, readonly=True)
        t.insert('1.0', r['description'])
        t.configure(state='disabled')

    def next_review(self):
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

    def open_document(self):
        r = self.get()
        if not r or not r.get('file'):
            return
        try:
            if not Path(r['file']).is_file():
                raise FileNotFoundError(r['file'])
            open_path(r['file'])
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir documento')
            feedback.show_error(self, 'file_missing', actions=self.error_actions(r))

    def mark_dirty(self, *_):
        if self.current and not self.loading_editor and not self.busy:
            self.editor_dirty = True
            if self.get() and (self.get()['channel'] or self.get().get('file')):
                self.reviewbtn.configure(state='normal')

    def on_edit(self, *_):
        if self.ingredients.edit_modified():
            self.mark_dirty()
            self.ingredients.edit_modified(False)

    def check_edits(self):
        if not self.editor_dirty:
            return True
        answer = feedback.choose(
            self,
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

    def select_row(self, vid=None):
        if vid == self.current:
            self.update_view()
            return
        if not self.check_edits():
            if self.current:
                self.recipes._mark(self.current)
            return
        self.load_editor(vid)
        self.update_view()

    def load_editor(self, vid):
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
        evidence = set()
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
    def save_review(self):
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
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return False
        self.editor_dirty = False
        self.refresh()
        self.update_notebox(r)
        return True

    def approve(self):
        if self.get() and self.get().get('file'):
            self.update_document()
            return
        if not self.save_review():
            return
        r = self.get()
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
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.refresh()
        self.update_notebox(r)
        order = list(self.recipes.get_children())
        idx = order.index(r['id'])
        next_id = next(
            (
                x
                for x in order[idx + 1 :] + order[:idx]
                if not self.get(x)['approved']
                and (
                    self.get(x).get('export_warning')
                    or (
                        not self.get(x).get('file') and self.get(x)['status'] not in ('pending', 'processing')
                    )
                )
            ),
            None,
        )
        if next_id:
            self.toast('Aprovada ✓ Indo para a próxima.')
            self.recipes.selection_set(next_id)
            self.recipes.see(next_id)
        else:
            ready = len(self.exportable())
            self.toast(
                f'Tudo conferido ✓ Clique em Criar documentos ({ready}).' if ready else 'Aprovada ✓',
            )

    def confirm_remote(self):
        r = self.get()
        if self.busy or not r or not r.get('remote_update_required'):
            return
        if not feedback.ask(
            self,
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
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.refresh()
        self.update_notebox(r)

    def video(self, vid=None):
        r = self.get(vid)
        if r and r['id']:
            url = 'https://www.youtube.com/watch?v=' + r['id']
            try:
                if not webbrowser.open(url):
                    raise OSError('browser unavailable')
            except (OSError, webbrowser.Error):
                self.root.clipboard_clear()
                self.root.clipboard_append(url)
                self.inform(
                    'Não consegui abrir o navegador',
                    'Copiei o link do vídeo para você. Abra o navegador e aperte Ctrl+V na barra de endereço.',
                )

    def preview(self):
        r = self.get()
        if not r:
            return
        draft = dict(r, name=self.name.get(), ingredients=self.ingredients.get('1.0', 'end-1c'))
        if self.editor_dirty:
            draft.update(approved=False, extraction_status='review')
        w = tk.Toplevel(self.root)
        w.title('Prévia do documento')
        w.geometry(f'{self.px(700)}x{self.px(680)}')
        w.configure(bg=self.colors['bg'])
        frame = tk.Frame(w, bg=self.colors['bg'], padx=self.px(18), pady=self.px(18))
        frame.pack(fill='both', expand=True)
        template = self.active_template()
        head = tk.Frame(frame, bg=self.colors['bg'])
        head.pack(fill='x', pady=(0, self.px(10)))
        ttk.Label(head, text=f'Modelo: {template["name"]}', style='Sub.TLabel').pack(side='left')

        def change_template():
            w.destroy()
            self.template_editor()

        ttk.Button(head, text='Mudar modelo…', style='Ghost.TButton', command=change_template).pack(
            side='right'
        )
        page = DocPreview(self, frame)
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
            )
        )
        self.preview_page = page

    def save_pdf(self, vid=None, convert=None):
        """⋯ → "Salvar esta receita em PDF": made next to the document, by Word or LibreOffice."""
        r = self.get(vid)
        if not r or not r.get('file'):
            return
        convert = convert or save_pdf
        self.toast('Criando o PDF… pode levar alguns segundos.', 'info')
        results = queue.Queue()
        source = r['file']

        def run():
            try:
                results.put(convert(source))
            except AppError as exc:
                results.put(exc)
            except Exception as exc:
                diagnostic(self.home, exc, 'pdf')
                results.put(AppError('pdf_failed', detail=type(exc).__name__))

        def check():
            try:
                value = results.get_nowait()
            except queue.Empty:
                self.root.after(200, check)
                return
            if isinstance(value, AppError):
                feedback.show_error(self, value, actions={RETRY: lambda: self.save_pdf(r['id'], convert)})
            else:
                self.last_pdf = value
                self.toast('PDF criado ✓', action=lambda: open_path(value), action_label='Abrir')

        threading.Thread(target=run, daemon=True).start()
        self.root.after(200, check)
