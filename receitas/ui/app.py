"""Main window: days, the recipe list and the side-by-side review editor."""

import copy
import queue
import threading
import tkinter as tk
import webbrowser
from datetime import date, datetime
from pathlib import Path
from tkinter import messagebox

from receitas import __version__
from receitas.config.store import ConfigStore, app_home
from receitas.config.validation import effective_keys
from receitas.documents.formatting import recipe_title
from receitas.documents.template import render_template
from receitas.documents.updater import snapshot
from receitas.domain.parsing import parse_email
from receitas.domain.review import eligible_for_export, needs_warning, warning_summary
from receitas.storage.files import atomic_json, atomic_text, day_name
from receitas.storage.recovery import clean_cleared, clean_draft, diagnostic, load_recoverable, load_rows
from receitas.system.desktop import open_path
from receitas.ui.dialogs import Extras
from receitas.ui.layout import LayoutMixin
from receitas.ui.settings_window import SettingsMixin
from receitas.ui.theme import BG, ThemeMixin
from receitas.ui.workers import WorkersMixin

APP_HOME = app_home()


LABELS = {
    'pending': 'Aguardando',
    'processing': 'Processando…',
    'grounded': 'Lista localizada',
    'review': 'Revisão necessária',
    'error': 'Erro — tentar novamente',
    'approved': 'Aprovada',
    'saved': 'Documento criado',
    'uploaded': 'Enviada / copiada',
    'save_error': 'Erro ao gerar',
    'upload_error': 'Erro no envio',
}


class App(ThemeMixin, LayoutMixin, WorkersMixin, SettingsMixin, Extras):
    def __init__(self, root, home=None):
        self.root = root
        self.home = Path(home or APP_HOME)
        self.home.mkdir(parents=True, exist_ok=True)
        self.token = self.home / 'drive-token.json'
        self.store = ConfigStore(self.home)
        self.history_unsaved = False
        self.recovery_notices = []
        # All user settings and keys live in one UI-managed file; no .env editing.
        self.settings, self.local_keys, self.migrated = self.store.load(self.recovery_notices)
        self.keys = effective_keys(self.local_keys)
        self.iso = date.today().isoformat()
        self.rows = []
        self.busy = False
        self.stop = threading.Event()
        self.events = queue.Queue()
        self.current = None
        self.editor_dirty = False
        self.loading_editor = False
        self.auto_after_export = False
        self.auto_after_process = False
        self.stage = ''
        self.progress_failed = False
        self.animation_phase = 0
        self.text_widgets = []
        self.compact_layout = None
        self.completed_count = 0
        root.title('Esquematizador de Receitas • ' + __version__)
        root.geometry(
            f'{min(1160, root.winfo_screenwidth() - 60)}x{min(790, root.winfo_screenheight() - 55)}'
        )
        root.minsize(850, 580)
        root.configure(bg=BG)
        self.install_icon()
        self.style()
        self.build()
        self.style()
        self.load_day()
        self.update_mode()
        self.adjust_access_size()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll_id = root.after(80, self.poll)
        self.anim_id = root.after(60, self.animate)
        self.draft_id = None
        self.restore_draft()
        self.input.bind('<<Modified>>', self.draft_changed, add='+')
        self.input.edit_modified(False)
        self.show_recovery()

    def choose_date(self):
        self.calendar_window()

    def offer_startup_clear(self):
        if not self.rows and not self.input.get('1.0', 'end-1c').strip():
            return
        self.clear_list(startup=True)

    def clear_list(self, startup=False):
        if self.busy or not self.ensure_history_saved():
            return
        pasted = self.input.get('1.0', 'end-1c')
        if not self.rows and not pasted.strip():
            return
        if not self.check_edits():
            return
        title = 'Continuar ou começar uma nova lista?' if startup else 'Limpar lista'
        message = (
            f'Foram encontradas {len(self.rows)} receita(s) ou links salvos para {day_name(self.iso)}.\n\nDeseja limpar a lista e começar novamente?\n\nSim: limpa a lista. Não: continua de onde parou.'
            if startup
            else 'Limpar os links e as receitas deste dia?'
        )
        message += '\n\nOs documentos não serão apagados. A última lista poderá ser recuperada em Mais opções → Restaurar última lista limpa.'
        if not messagebox.askyesno(title, message, parent=self.root, default=messagebox.NO):
            return
        try:
            backup = self.home / 'cleared' / f'{self.iso}.json'
            if backup.exists():
                atomic_text(
                    self.home / 'cleared-archive' / self.iso / f'{datetime.now():%Y%m%d-%H%M%S-%f}.json',
                    backup.read_text(encoding='utf-8'),
                )
            atomic_json(backup, {'rows': self.rows, 'input': pasted})
            atomic_json(self.statefile(), [])
            try:
                self.draft_path().unlink(missing_ok=True)
            except OSError:  # The saved backup remains authoritative; debounce will retry clearing the draft.
                pass
        except OSError:
            messagebox.showerror(
                'Limpar lista', 'Não foi possível salvar a cópia de segurança. Nada foi limpo.'
            )
            return
        self.rows = []
        self.current = None
        self.input.delete('1.0', 'end')
        self.save_draft()
        self.refresh()
        self.load_editor(None)
        self.refresh_history()
        self.completed_count = 0
        self.progress['value'] = 0
        self.status.set('Lista limpa. Documentos preservados.')

    def restore_list(self):
        if self.busy or not self.ensure_history_saved():
            return
        if self.rows or self.input.get('1.0', 'end-1c').strip():
            messagebox.showinfo(
                'Restaurar lista', 'A lista precisa estar vazia para restaurar sem perder dados.'
            )
            return
        data = load_recoverable(
            self.home / 'cleared' / f'{self.iso}.json', None, clean_cleared, self.recovery_notices
        )
        self.show_recovery()
        if not data:
            return
        atomic_json(self.statefile(), data['rows'])
        self.load_day()
        self.input.insert('1.0', data.get('input', ''))
        self.save_draft()
        self.status.set('Lista restaurada.')

    def show_recovery(self):
        if self.recovery_notices:
            notices = '\n\n'.join(self.recovery_notices)
            self.recovery_notices.clear()
            self.root.after_idle(
                lambda: messagebox.showwarning('Dados recuperados', notices, parent=self.root)
            )

    def draft_path(self):
        return self.home / 'drafts' / f'{self.iso}.json'

    def save_draft(self):
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
            self.draft_id = None
        text = self.input.get('1.0', 'end-1c')
        try:
            if text.strip():
                atomic_json(self.draft_path(), text)
            else:
                self.draft_path().unlink(missing_ok=True)
            return True
        except OSError as exc:
            diagnostic(self.home, exc, 'rascunho')
            self.status.set('Não foi possível salvar os links. Confira o disco e as permissões.')
            return False

    def draft_changed(self, _=None):
        if not self.input.edit_modified():
            return
        self.input.edit_modified(False)
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
        self.draft_id = self.root.after(500, self.save_draft)

    def restore_draft(self):
        draft = load_recoverable(self.draft_path(), '', clean_draft, self.recovery_notices)
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', draft)

    def statefile(self):
        return self.home / 'days' / (self.iso + '.json')

    def persist(self):
        atomic_json(self.statefile(), self.rows)
        self.history_unsaved = False
        self.refresh_history()

    def refresh_history(self):
        values = []
        for path in sorted((self.home / 'days').glob('*.json'), reverse=True):
            try:
                values.append(day_name(date.fromisoformat(path.stem).isoformat()))
            except ValueError:
                continue
        self.historybox.configure(values=values)

    def today(self):
        if self.busy:
            return
        self.dayvar.set(day_name(date.today().isoformat()))
        self.change_day(date.today().isoformat())

    def pick_history(self, _=None):
        if self.busy:
            return
        value = self.historyvar.get()
        self.historyvar.set('Histórico…')
        if value:
            self.dayvar.set(value)
            self.change_day()

    def copy_ingredients(self):
        if self.busy or not self.get():
            return
        value = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not value:
            self.status.set('Não há ingredientes para copiar.')
            return
        # Keep the warning when copying an unapproved, uncertain ingredient list.
        r = self.get()
        if self.editor_dirty or r.get('document_dirty') or needs_warning(r):
            value = 'CONFERIR LISTA:\n' + value
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.status.set('Lista copiada. ♡')

    def open_selected_document(self, event):
        vid = self.tree.identify_row(event.y)
        if vid and vid == self.current:
            r = self.get(vid)
            if r and r.get('file'):
                self.open_document()
            elif r and r['status'] in ('error', 'review', 'save_error', 'upload_error'):
                self.show_note()

    def load_day(self):
        self.rows = load_rows(self.statefile(), self.recovery_notices)
        self.current = None
        self.editor_dirty = False
        for r in self.rows:
            if r['status'] == 'processing':
                r['status'] = 'pending'
            r.setdefault(
                'extraction_status',
                r['status'] if r['status'] in ('pending', 'grounded', 'review', 'error') else 'review',
            )
            r.setdefault('export_warning', False)
        self.refresh()
        self.load_editor(None)
        if self.rows:
            self.tree.selection_set(self.rows[0]['id'])
            self.load_editor(self.rows[0]['id'])
        self.refresh_history()
        self.status.set(
            f'{len(self.rows)} {"receita" if len(self.rows) == 1 else "receitas"} em {day_name(self.iso)}.'
        )
        self.completed_count = 0
        self.progress['value'] = 0
        self.update_controls()

    def change_day(self, exact=None):
        if self.busy:
            return
        if not self.check_edits() or not self.ensure_history_saved():
            self.dayvar.set(day_name(self.iso))
            return
        try:
            target = exact or datetime.strptime(self.dayvar.get(), '%d-%m-%y').date().isoformat()
        except ValueError:
            messagebox.showerror('Data inválida', 'Use DD-MM-AA, por exemplo 25-11-26.')
            self.dayvar.set(day_name(self.iso))
            return
        if target == self.iso:
            self.dayvar.set(day_name(self.iso))
            return
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
            self.draft_id = None
        draft = self.input.get('1.0', 'end-1c')
        try:
            if draft.strip():
                atomic_json(self.home / 'drafts' / f'{self.iso}.json', draft)
            elif (self.home / 'drafts' / f'{self.iso}.json').exists():
                (self.home / 'drafts' / f'{self.iso}.json').unlink()
            next_draft = load_recoverable(
                self.home / 'drafts' / f'{target}.json', '', clean_draft, self.recovery_notices
            )
            # Preflight history before switching the UI to the new date.
            load_rows(self.home / 'days' / f'{target}.json', self.recovery_notices)
        except OSError:
            messagebox.showerror(
                'Data', 'Não foi possível salvar os links deste dia. A data não foi alterada.'
            )
            self.dayvar.set(day_name(self.iso))
            return
        self.iso = target
        self.dayvar.set(day_name(self.iso))
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', next_draft)
        self.load_day()
        self.show_recovery()

    def refresh(self):
        ids = {r['id'] for r in self.rows}
        for x in self.tree.get_children():
            if x not in ids:
                self.tree.delete(x)
        for r in self.rows:
            warning = r.get('export_warning', False) and bool(r.get('file'))
            label = LABELS.get(r['status'], r['status'])
            if warning and r['status'] in ('saved', 'uploaded'):
                label = 'Gerada • conferir' if r['status'] == 'saved' else 'No Drive • conferir'
            tag = (
                'warning'
                if (warning or r.get('document_dirty') or r.get('remote_update_required'))
                and r['status'] in ('saved', 'uploaded')
                else r['status']
            )
            if r.get('document_dirty'):
                label = 'Atualizar documento'
            elif r.get('remote_update_required'):
                label = 'Conferir cópia no Drive'
            values = (recipe_title(r['name']) or '(nome do vídeo)', label)
            if self.busy and r['id'] in getattr(self, 'active_ids', set()):
                label = 'Processando…'
                tag = 'processing'
                values = (values[0], label)
            mark = (
                '…'
                if tag == 'processing'
                else '!'
                if tag in ('warning', 'review', 'error', 'save_error', 'upload_error')
                else '✓'
                if tag in ('approved', 'saved', 'uploaded')
                else '•'
                if tag == 'grounded'
                else '○'
            )
            text = f'{mark}  {values[0]}'
            if self.tree.exists(r['id']):
                if (
                    self.tree.item(r['id'], 'text') != text
                    or tuple(self.tree.item(r['id'], 'values')) != values
                    or tuple(self.tree.item(r['id'], 'tags')) != (tag,)
                ):
                    self.tree.item(r['id'], text=text, values=values, tags=(tag,))
            else:
                self.tree.insert('', 'end', iid=r['id'], text=text, values=values, tags=(tag,))
        self.update_counts()
        self.update_controls()

    def update_counts(self):
        pending = sum(r['status'] == 'pending' for r in self.rows)
        warnings = sum(
            bool(
                r.get('export_warning')
                or r.get('document_dirty')
                or r.get('remote_update_required')
                or r['status'] in ('review', 'error', 'save_error', 'upload_error')
            )
            for r in self.rows
        )
        saved = sum(bool(r['file']) for r in self.rows)
        self.counts.set(
            f'{len(self.rows)} {"receita" if len(self.rows) == 1 else "receitas"} · {warnings} {"alerta" if warnings == 1 else "alertas"}'
            + (
                ''
                if self.compact_layout
                else f'\n{pending} a buscar · {saved} {"arquivo" if saved == 1 else "arquivos"}'
            )
        )

    def update_mode(self):
        auto = self.settings['auto_generate']
        self.mode_text.set(
            (
                'Automático · Gere tudo de uma vez. Confira os alertas.'
                if auto
                else 'Revisão · Busque, compare e aprove as listas.'
            )
            + (
                '  |  Configure as chaves de API.'
                if not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'))
                else ''
            )
        )
        self.runbtn.configure(text='Gerar receitas' if auto else 'Buscar ingredientes')
        self.exportbtn.configure(text='Gerar restantes' if auto else 'Gerar aprovadas')
        self.update_controls()

    def update_controls(self):
        if self.busy:
            return
        row = self.get()
        can_export = any(eligible_for_export(r, self.settings['auto_generate']) for r in self.rows)
        for widget, enabled in (
            (
                self.reviewbtn,
                bool(
                    row
                    and row['ingredients']
                    and (row['channel'] or row.get('file'))
                    and (
                        not row.get('file')
                        or row.get('document_dirty')
                        or row.get('export_warning')
                        or self.editor_dirty
                    )
                ),
            ),
            (self.nameentry, bool(row)),
            (self.docbtn, bool(row and row.get('file'))),
            (self.videobtn, bool(row)),
            (self.detailsbtn, bool(row)),
        ):
            widget.configure(state='normal' if enabled else 'disabled')
        self.reviewbtn.configure(
            text='Atualizar documento' if row and row.get('file') else '✓ Conferi e aprovo'
        )
        if row and row.get('file'):
            self.nameentry.configure(state='readonly')
        self.exportbtn.pack_forget()
        self.stopbtn.pack_forget()
        if can_export:
            self.exportbtn.pack(side='right', before=self.activity_label)
        self.docbtn.pack_forget()
        if row and row.get('file'):
            self.docbtn.pack(side='left', padx=6)
        self.menu.entryconfigure(self.menu_actions['next'], state='normal' if self.rows else 'disabled')
        for key in ('note', 'original', 'copy', 'save', 'preview', 'retry', 'remove'):
            self.menu.entryconfigure(self.menu_actions[key], state='normal' if row else 'disabled')
        self.menu.entryconfigure(
            self.menu_actions['remote'],
            state='normal' if row and row.get('remote_update_required') else 'disabled',
        )
        self.menu.entryconfigure(
            self.menu_actions['sync'],
            state='normal'
            if self.settings['drive_mode'] != 'off'
            and any(
                r.get('file') and not r.get('uploaded') and not r.get('document_dirty') for r in self.rows
            )
            else 'disabled',
        )
        self.menu.entryconfigure(
            self.menu_actions['restore'],
            state='normal'
            if not self.rows and (self.home / 'cleared' / f'{self.iso}.json').exists()
            else 'disabled',
        )
        self.ingredients.configure(state='normal' if row else 'disabled')

    def show_note(self):
        r = self.get()
        if r:
            messagebox.showinfo(
                'Detalhes da receita',
                warning_summary(r) + '\n\n' + (r.get('note') or 'Sem observações adicionais.'),
                parent=self.root,
            )

    def show_original(self):
        r = self.get()
        if not r:
            return
        w = tk.Toplevel(self.root)
        w.title('Descrição original do vídeo')
        w.geometry('680x480')
        t = self.textbox(w)
        t.insert('1.0', r['description'])
        t.configure(state='disabled')

    def row_note(self, r):
        return warning_summary(r)

    def next_review(self):
        if self.busy:
            return
        ids = [
            r['id']
            for r in self.rows
            if (not r.get('approved') and not r.get('file'))
            or r.get('export_warning')
            or r.get('document_dirty')
            or r.get('remote_update_required')
        ]
        if not ids:
            self.status.set('Nenhuma receita aguardando conferência.')
            return
        target = ids[(ids.index(self.current) + 1) % len(ids)] if self.current in ids else ids[0]
        self.tree.selection_set(target)
        self.tree.see(target)

    def open_document(self):
        r = self.get()
        if not r or not r.get('file'):
            self.status.set('Selecione uma receita com documento criado.')
            return
        try:
            if not Path(r['file']).is_file():
                raise FileNotFoundError(r['file'])
            open_path(r['file'])
        except OSError:
            messagebox.showerror('Documento', 'Não foi possível abrir o arquivo. Confira a pasta local.')

    def get(self, vid=None):
        return next((r for r in self.rows if r['id'] == (vid or self.current)), None)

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
        answer = messagebox.askyesnocancel('Alterações não salvas', 'Salvar as alterações da receita atual?')
        if answer is None:
            return False
        if answer:
            return self.save_review()
        self.load_editor(self.current)
        return True

    def select_row(self, _=None):
        selected = self.tree.selection()
        vid = selected[0] if selected else None
        if vid == self.current:
            return
        if not self.check_edits():
            if self.current:
                self.tree.selection_set(self.current)
            return
        self.load_editor(vid)

    def load_editor(self, vid):
        self.loading_editor = True
        self.current = vid
        r = self.get()
        self.name.set(r['name'] if r else '')
        self.channel.set((r['channel'] or 'Canal ainda não consultado') if r else 'Selecione uma receita.')
        self.note.set(self.row_note(r) if r else 'Selecione uma receita à esquerda para comparar as listas.')
        self.note_label.configure(
            style='Warning.TLabel'
            if r
            and (
                r.get('export_warning')
                or r.get('document_dirty')
                or r.get('remote_update_required')
                or r['status'] in ('review', 'error', 'save_error', 'upload_error')
            )
            else 'Sub.TLabel'
        )
        self.detailsbtn.configure(state='normal' if r else 'disabled')
        self.ingredients.configure(state='normal')
        self.ingredients.delete('1.0', 'end')
        self.ingredients.insert('1.0', r['ingredients'] if r else '')
        self.ingredients.edit_modified(False)
        self.source.configure(state='normal')
        self.source.delete('1.0', 'end')
        if r:
            evidence = {x['line'] for x in r['evidence']}
            self.source.tag_configure('evidence', background=self.highlight, foreground=self.palette[1])
            self.source_title.set(
                'Transcrição do vídeo' if r.get('source_kind') == 'transcript' else 'Descrição original'
            )
            self.source.insert(
                '1.0', r.get('transcript', '') if r.get('source_kind') == 'transcript' else r['description']
            )
            for i in evidence:
                self.source.tag_add('evidence', f'{i}.0', f'{i}.end +1c')
        if r and evidence:
            self.source.see(f'{min(evidence)}.0')
        elif r:
            self.source.yview_moveto(0)
        if not r:
            self.source_title.set('Descrição original')
        self.source.configure(state='disabled')
        self.ingredients.edit_reset()
        self.ingredients.edit_modified(False)
        self.editor_dirty = False
        self.loading_editor = False
        if self.busy:
            self.ingredients.configure(state='disabled')
            self.videobtn.configure(state='normal' if r else 'disabled')
            self.docbtn.configure(state='normal' if r and r.get('file') else 'disabled')
        else:
            self.update_controls()

    def paste(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            messagebox.showinfo('Área de transferência', 'Copie o e-mail primeiro.')
            return
        existing = self.input.get('1.0', 'end-1c')
        self.input.insert('end', ('\n' if existing.strip() else '') + text)
        self.input.focus_set()
        self.status.set('Links colados. Clique no botão principal para continuar.')

    def add(self):
        new, dup = parse_email(self.input.get('1.0', 'end'))
        known = {r['id'] for r in self.rows}
        fresh = [r for r in new if r['id'] not in known]
        if not new:
            messagebox.showinfo('Nenhum link', 'Cole links válidos de vídeos do YouTube.')
            return
        previous = self.rows[:]
        self.rows.extend(fresh)
        try:
            self.persist()
        except OSError as exc:
            self.rows = previous
            diagnostic(self.home, exc, 'adicionar links')
            messagebox.showerror(
                'Não foi possível salvar',
                'Confira o espaço e as permissões da pasta de dados. Os links continuam no campo.',
            )
            return False
        self.refresh()
        self.status.set(
            f'{len(fresh)} adicionada(s); {dup + len(new) - len(fresh)} duplicada(s) ignorada(s).'
        )
        if fresh and not self.current:
            self.tree.selection_set(fresh[0]['id'])
            self.tree.see(fresh[0]['id'])
            self.load_editor(fresh[0]['id'])
        self.input.delete('1.0', 'end')
        self.save_draft()
        return True

    def remove(self):
        r = self.get()
        if not r or not self.check_edits():
            return
        if not messagebox.askyesno(
            'Remover receita',
            'Remover esta receita da lista do dia? Documentos já criados não serão apagados.',
        ):
            return
        previous = self.rows[:]
        self.rows.remove(r)
        try:
            self.persist()
        except OSError as exc:
            self.rows = previous
            diagnostic(self.home, exc, 'remover receita')
            messagebox.showerror(
                'Não foi possível remover', 'Confira o espaço e as permissões. A receita foi mantida.'
            )
            return
        self.current = None
        self.refresh()
        self.load_editor(None)

    def save_review(self):
        r = self.get()
        if not r or self.busy:
            return False
        name = self.name.get().strip()
        ing = self.ingredients.get('1.0', 'end-1c').strip().lower()
        if not name:
            messagebox.showwarning('Nome necessário', 'Digite o nome da receita.')
            return False
        previous = copy.deepcopy(r)
        if name != r['name'] or ing != r['ingredients']:
            if r.get('file'):
                if name != r['name']:
                    messagebox.showwarning(
                        'Nome do documento',
                        'O nome de uma receita já exportada não pode ser alterado aqui. Renomeie no Word/Drive se necessário.',
                    )
                    return False
                if 'document_ingredients' not in r:
                    r.update(snapshot(r))
                r.update(
                    ingredients=ing,
                    approved=False,
                    document_dirty=(ing != r['document_ingredients']),
                    extraction_status='review',
                    note='Lista editada manualmente. Use Atualizar documento para aplicar as alterações ao arquivo existente.',
                )
                if not r['document_dirty']:
                    r['approved'] = r.get('document_approved', False)
                    r['extraction_status'] = r.get(
                        'document_extraction_status', 'review' if r.get('export_warning') else 'grounded'
                    )
                    r['note'] = 'A lista corresponde novamente ao documento salvo.'
            else:
                r.update(
                    name=name,
                    ingredients=ing,
                    approved=False,
                    status='review',
                    extraction_status='review',
                    export_warning=False,
                    note='Lista ou nome editado manualmente. Confira no vídeo antes de aprovar.',
                )
        try:
            self.persist()
        except OSError as exc:
            r.clear()
            r.update(previous)
            diagnostic(self.home, exc, 'salvar revisão')
            messagebox.showerror(
                'Não foi possível salvar',
                'Confira o espaço e as permissões. Suas alterações continuam no editor.',
            )
            return False
        self.editor_dirty = False
        self.refresh()
        self.note.set(self.row_note(r))
        self.note_label.configure(
            style='Warning.TLabel'
            if r.get('document_dirty') or r.get('export_warning') or r['status'] == 'review'
            else 'Sub.TLabel'
        )
        return True

    def approve(self):
        if self.get() and self.get().get('file'):
            self.update_document()
            return
        if not self.save_review():
            return
        r = self.get()
        if not r['channel'] or not r['ingredients'].strip():
            messagebox.showwarning(
                'Informações incompletas',
                'Busque os dados do vídeo e preencha os ingredientes antes de aprovar.',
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
            messagebox.showerror(
                'Não foi possível aprovar', 'Confira o espaço e as permissões. Tente novamente.'
            )
            return
        self.refresh()
        self.status.set('Receita aprovada. Gere os documentos quando terminar.')
        children = self.tree.get_children()
        idx = children.index(r['id'])
        next_id = next(
            (
                x
                for x in children[idx + 1 :] + children[:idx]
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
            self.tree.selection_set(next_id)
            self.tree.see(next_id)

    def confirm_remote(self):
        r = self.get()
        if self.busy or not r or not r.get('remote_update_required'):
            return
        if not messagebox.askyesno(
            'Cópia do Drive',
            'Você já conferiu e atualizou a lista na cópia do Google Drive? Isso apenas remove o lembrete; nenhum arquivo será alterado.',
            parent=self.root,
        ):
            return
        previous = copy.deepcopy(r)
        r['remote_update_required'] = False
        try:
            self.persist()
        except OSError as exc:
            r.update(previous)
            diagnostic(self.home, exc, 'conferir cópia')
            messagebox.showerror('Histórico', 'Não foi possível salvar. Tente novamente.')
            return
        self.refresh()
        self.note.set(self.row_note(r))

    def video(self):
        r = self.get()
        if r and r['id']:
            try:
                if not webbrowser.open('https://www.youtube.com/watch?v=' + r['id']):
                    raise OSError('browser unavailable')
            except (OSError, webbrowser.Error):
                messagebox.showerror(
                    'Navegador',
                    'Não foi possível abrir o navegador. Configure um navegador padrão ou copie o link: https://www.youtube.com/watch?v='
                    + r['id'],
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
        w.geometry('680x650')
        t = self.textbox(w)
        t.insert(
            '1.0',
            render_template(
                draft,
                self.settings['template'],
                self.iso,
                warning=(
                    draft.get('export_warning', False)
                    or (self.settings['auto_generate'] and needs_warning(draft))
                ),
                author=self.settings['author'],
                formatting=self.settings,
            ),
        )
        t.configure(state='disabled')

    def ensure_history_saved(self):
        if not self.history_unsaved:
            return True
        try:
            self.persist()
            return True
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico pendente')
            messagebox.showerror(
                'Histórico não salvo',
                'Ainda há resultados sem salvar. Libere espaço ou corrija as permissões e tente novamente.',
            )
            return False

    def save_history(self):
        if self.busy:
            return
        try:
            self.persist()
            self.status.set('Histórico salvo.')
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico manual')
            messagebox.showerror('Histórico', 'Não foi possível salvar. Confira o disco e as permissões.')

    def open_folder(self):
        p = Path(self.settings['output']).expanduser() / day_name(self.iso)
        try:
            p.mkdir(parents=True, exist_ok=True)
            open_path(p)
        except OSError:
            messagebox.showerror('Pasta', 'Não foi possível abrir a pasta:\n' + str(p))

    def close(self):
        if self.busy:
            if getattr(self, 'close_when_idle', False):
                return
            if messagebox.askyesno(
                'Fechar o aplicativo',
                'Algumas receitas ainda estão em andamento. Pausar e fechar assim que elas terminarem?\n\n'
                'Nada do que já foi feito será perdido.',
                parent=self.root,
            ):
                self.close_when_idle = True
                self.pause()
                self.status.set('Fechando assim que as receitas em andamento terminarem…')
            return
        if self.check_edits() and self.ensure_history_saved():
            if not self.save_draft() and not messagebox.askyesno(
                'Links não salvos', 'Não foi possível salvar os links. Fechar mesmo assim?'
            ):
                return
            # Cancel pending layout, draft, guide and dialog callbacks before destroying Tk.
            for callback in self.root.tk.splitlist(self.root.tk.call('after', 'info')):
                try:
                    self.root.after_cancel(callback)
                except tk.TclError:
                    pass
            self.closed = True
            self.root.destroy()
