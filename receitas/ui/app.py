"""Main window: days, recipe cards and the side-by-side review panel."""

import copy
import queue
import threading
import tkinter as tk
import webbrowser
from datetime import date, datetime
from pathlib import Path
from tkinter import ttk

from receitas.config.store import ConfigStore, app_home
from receitas.config.validation import effective_keys
from receitas.documents.formatting import recipe_title
from receitas.documents.template import render
from receitas.documents.updater import snapshot
from receitas.domain.parsing import parse_email
from receitas.domain.review import ATTENTION, card_state, eligible_for_export, needs_warning
from receitas.errors import (
    OPEN_AI,
    OPEN_DATA,
    OPEN_DRIVE,
    OPEN_KEYS,
    OPEN_SETTINGS,
    OPEN_VIDEO,
    RETRY,
    AppError,
)
from receitas.storage.files import atomic_json, atomic_text, day_name
from receitas.storage.recovery import clean_cleared, clean_draft, diagnostic, load_recoverable, load_rows
from receitas.system.desktop import open_path
from receitas.ui import feedback
from receitas.ui.cards import ThumbnailCache, thumbnail_photo
from receitas.ui.dialogs import Extras
from receitas.ui.layout import LayoutMixin
from receitas.ui.settings_window import SettingsMixin
from receitas.ui.template_editor import DocPreview, TemplatesMixin
from receitas.ui.theme import BG, ThemeMixin
from receitas.ui.updates import UpdatesMixin
from receitas.ui.workers import WorkersMixin

APP_HOME = app_home()


class App(ThemeMixin, LayoutMixin, WorkersMixin, SettingsMixin, TemplatesMixin, UpdatesMixin, Extras):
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
        self.summary = None
        self.active_ids = set()
        self.last_error = None
        self.thumbs = ThumbnailCache(
            self.home / 'thumbs',
            lambda vid: self.events.put(('thumb', vid)),
            enabled=self.settings.get('show_thumbnails', True),
        )
        root.title('Esquematizador de Receitas')
        root.geometry(
            f'{min(1240, root.winfo_screenwidth() - 60)}x{min(840, root.winfo_screenheight() - 60)}'
        )
        root.minsize(760, 560)
        root.configure(bg=BG)
        self.install_icon()
        self.style()
        self.build()
        self.load_day()
        self.update_mode()
        self.adjust_access_size()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll_id = root.after(80, self.poll)
        self.anim_id = root.after(60, self.animate)
        self.theme_watch_id = root.after(5000, self.watch_system_theme)
        self.draft_id = None
        self.restore_draft()
        self.input.bind('<<Modified>>', self.draft_changed, add='+')
        self.input.edit_modified(False)
        self.update_placeholder()
        self.show_recovery()

    def toaster_ready(self):
        self.toaster = feedback.Toaster(self)

    def toast(self, text, kind='success', action=None, action_label='Desfazer'):
        return self.toaster.show(text, kind, action=action, action_label=action_label)

    def inform(self, title, message, icon='help'):
        feedback.choose(self, title, message, [('Entendi', True, 'primary')], icon=icon, escape=True)

    def error_actions(self, row=None):
        """Buttons the friendly error window can offer, wired to the right places."""
        actions = {
            OPEN_SETTINGS: lambda: self.settings_window('routine'),
            OPEN_KEYS: lambda: self.settings_window('keys'),
            OPEN_AI: lambda: self.settings_window('ai'),
            OPEN_DRIVE: lambda: self.settings_window('drive'),
            OPEN_DATA: self.open_data_folder,
        }
        if row is not None:
            actions[RETRY] = lambda: self.retry(row['id'], confirm=False)
            actions[OPEN_VIDEO] = lambda: self.video(row['id'])
        return actions

    def choose_date(self):
        self.calendar_window()

    # --- clearing and restoring -------------------------------------------
    def clear_list(self):
        if self.busy or not self.ensure_history_saved():
            return
        pasted = self.input.get('1.0', 'end-1c')
        if not self.rows and not pasted.strip():
            return
        if not self.check_edits():
            return
        count = len(self.rows)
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
        except OSError as exc:
            diagnostic(self.home, exc, 'limpar lista')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.rows = []
        self.current = None
        self.summary = None
        self.input.delete('1.0', 'end')
        self.save_draft()
        self.load_editor(None)
        self.refresh()
        self.completed_count = 0
        self.progress['value'] = 0
        self.status.set('Lista limpa. Os documentos continuam salvos.')
        what = f'{count} receita' + ('s' if count != 1 else '') if count else 'Os links'
        self.toast(f'{what} saíram da lista.', 'undo', action=self.restore_list)

    def restore_list(self):
        if self.busy or not self.ensure_history_saved():
            return
        if self.rows or self.input.get('1.0', 'end-1c').strip():
            self.inform(
                'A lista precisa estar vazia',
                'Para trazer de volta a lista apagada, primeiro limpe a lista atual. Assim nada se mistura.',
            )
            return
        data = load_recoverable(
            self.home / 'cleared' / f'{self.iso}.json', None, clean_cleared, self.recovery_notices
        )
        self.show_recovery()
        if not data:
            self.toast('Não há lista apagada para trazer de volta neste dia.', 'info')
            return
        try:
            atomic_json(self.statefile(), data['rows'])
        except OSError as exc:
            diagnostic(self.home, exc, 'restaurar lista')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.load_day()
        self.input.insert('1.0', data.get('input', ''))
        self.save_draft()
        self.update_placeholder()
        self.toast('A lista voltou.')

    def show_recovery(self):
        if self.recovery_notices:
            notices = '\n\n'.join(self.recovery_notices)
            self.recovery_notices.clear()
            self.root.after_idle(lambda: self.inform('Recuperei seus dados', notices, icon='alert'))

    # --- drafts and history ------------------------------------------------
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
            self.status.set('Não consegui guardar os links colados. Confira o espaço no computador.')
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

    def today(self):
        if self.busy:
            return
        self.change_day(date.today().isoformat())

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

    def open_selected_document(self, vid):
        if vid and vid == self.current:
            r = self.get(vid)
            if r and r.get('file'):
                self.open_document()
            elif r and card_state(r).kind == ATTENTION:
                self.show_note()

    def open_data_folder(self):
        try:
            open_path(self.home)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta de dados')
            self.inform('Pasta de dados', 'Seus dados ficam nesta pasta:\n\n' + str(self.home))

    # --- days ----------------------------------------------------------------
    def load_day(self):
        self.rows = load_rows(self.statefile(), self.recovery_notices)
        self.current = None
        self.editor_dirty = False
        self.summary = None
        for r in self.rows:
            if r['status'] == 'processing':
                r['status'] = 'pending'
            r.setdefault(
                'extraction_status',
                r['status'] if r['status'] in ('pending', 'grounded', 'review', 'error') else 'review',
            )
            r.setdefault('export_warning', False)
        self.recipes.selection_clear()
        self.refresh()
        self.load_editor(None)
        first = next((r['id'] for r in self.rows if card_state(r).kind == ATTENTION), None)
        if first and not self.compact_layout:
            self.recipes.selection_set(first)
        count = len(self.rows)
        self.status.set(
            f'{count} receita{"s" if count != 1 else ""} neste dia.'
            if count
            else 'Tudo pronto para começar ♡'
        )
        self.completed_count = 0
        self.progress['value'] = 0
        self.update_controls()
        self.update_view()

    def change_day(self, target):
        if self.busy:
            return
        if not self.check_edits() or not self.ensure_history_saved():
            return
        if target == self.iso:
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
        except OSError as exc:
            diagnostic(self.home, exc, 'trocar de dia')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.iso = target
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', next_draft)
        self.load_day()
        self.show_recovery()

    # --- cards -----------------------------------------------------------------
    def refresh(self):
        views = []
        for r in self.rows:
            working = self.busy and r['id'] in self.active_ids
            title = recipe_title(r['name']) or recipe_title(r.get('video_title', '')) or 'Receita sem nome'
            channel = r['channel'] or 'Canal ainda não consultado'
            views.append(
                (r['id'], title, channel, card_state(r, working), thumbnail_photo(self, self.thumbs, r['id']))
            )
        self.recipes.sync(views)
        self.update_counts()
        self.update_controls()

    def update_counts(self):
        total = len(self.rows)
        need = sum(card_state(r).kind == ATTENTION for r in self.rows)
        text = f'{total}'
        if need:
            text += f' · {need} precisa{"m" if need != 1 else ""} de você'
        self.counts.set(text)

    def update_mode(self):
        auto = self.settings['auto_generate']
        missing = not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'))
        self.mode_text.set(
            'Falta configurar as chaves: abra Configurações.'
            if missing
            else 'Modo automático: os documentos são criados sozinhos.'
            if auto
            else 'Você confere cada receita antes de criar o documento.'
        )
        self.runbtn.configure(text='Buscar e criar documentos' if auto else 'Buscar receitas')
        self.update_controls()

    def exportable(self):
        return [r for r in self.rows if eligible_for_export(r, self.settings['auto_generate'])]

    def update_controls(self):
        if self.busy:
            return
        row = self.get()
        ready = self.exportable()
        can_review = bool(
            row
            and row['ingredients']
            and (row['channel'] or row.get('file'))
            and (
                not row.get('file')
                or row.get('document_dirty')
                or row.get('export_warning')
                or self.editor_dirty
            )
        )
        self.reviewbtn.configure(
            state='normal' if can_review else 'disabled',
            text='Atualizar documento' if row and row.get('file') else 'Conferi e aprovo',
        )
        self.nameentry.configure(
            state='readonly' if row and row.get('file') else 'normal' if row else 'disabled'
        )
        self.docbtn.pack_forget()
        if row and row.get('file'):
            self.docbtn.pack(side='left')
        if ready:
            n = len(ready)
            self.exportbtn.configure(text=f'Criar documento{"s" if n != 1 else ""} ({n})')
            if not self.exportbtn.winfo_manager():
                self.exportbtn.pack(side='right')
        else:
            self.exportbtn.pack_forget()
        menu_state = {
            'next': bool(self.rows),
            'remote': bool(row and row.get('remote_update_required')),
            'sync': self.settings['drive_mode'] != 'off'
            and any(
                r.get('file') and not r.get('uploaded') and not r.get('document_dirty') for r in self.rows
            ),
            'restore': not self.rows and (self.home / 'cleared' / f'{self.iso}.json').exists(),
            'today': self.iso != date.today().isoformat(),
        }
        for key in ('note', 'original', 'copy', 'save', 'preview', 'retry', 'remove'):
            menu_state[key] = bool(row)
        menu_state['single'] = bool(
            row and not row.get('file') and eligible_for_export(row, self.settings['auto_generate'])
        )
        menu_state['retryfailed'] = bool(self.failed_rows())
        for key, enabled in menu_state.items():
            self.menu.entryconfigure(self.menu_actions[key], state='normal' if enabled else 'disabled')
        self.ingredients.configure(state='normal' if row else 'disabled')

    def update_notebox(self, r):
        if not r:
            return
        state = card_state(r, self.busy and r['id'] in self.active_ids)
        tone = {'ready': 'Ready', 'look': 'Look', 'attention': 'Attention'}.get(state.kind, 'Queued')
        ink = self.colors[f'{tone.lower()}_ink']
        icon = {'Ready': 'check', 'Look': 'eye', 'Attention': 'alert'}.get(tone, 'clock')
        self.notebox.configure(style=f'{tone}.TFrame')
        self.note_icon.configure(style=f'{tone}.TLabel', image=self.icon(icon, 18, ink))
        self.note_label.configure(style=f'{tone}.TLabel')
        self.detailsbtn.configure(style=f'{tone}.TButton')
        self.note.set(state.explanation)
        explain = state.kind in ('attention', 'look') and (r.get('error_kind') or r.get('note'))
        if explain and not self.detailsbtn.winfo_manager():
            self.detailsbtn.pack(side='right', anchor='n', padx=(self.px(8), 0))
        elif not explain:
            self.detailsbtn.pack_forget()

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
            self.source_title.set('Legendas do vídeo' if transcript else 'Descrição do vídeo')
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

    # --- adding and removing -------------------------------------------------------
    def paste(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            self.toast('Copie o e-mail primeiro (Ctrl+C) e depois clique em Colar.', 'info')
            return
        existing = self.input.get('1.0', 'end-1c')
        self.input.insert('end', ('\n' if existing.strip() else '') + text)
        self.input.focus_set()
        self.update_placeholder()
        found = len(parse_email(text)[0])
        self.status.set(
            f'Encontrei {found} link{"s" if found != 1 else ""} de vídeo. Agora é só clicar em {self.runbtn.cget("text")}.'
            if found
            else 'Não encontrei links de vídeos do YouTube no texto colado.'
        )

    def add(self):
        new, dup = parse_email(self.input.get('1.0', 'end'))
        known = {r['id'] for r in self.rows}
        fresh = [r for r in new if r['id'] not in known]
        if not new:
            self.inform(
                'Não encontrei links de vídeos',
                'O texto colado não tem links de vídeos do YouTube. Confira se copiou o e-mail inteiro e tente de novo.',
            )
            return False
        previous = self.rows[:]
        self.rows.extend(fresh)
        try:
            self.persist()
        except OSError as exc:
            self.rows = previous
            diagnostic(self.home, exc, 'adicionar links')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return False
        self.summary = None
        self.refresh()
        repeated = dup + len(new) - len(fresh)
        self.status.set(
            f'{len(fresh)} receita{"s" if len(fresh) != 1 else ""} nova{"s" if len(fresh) != 1 else ""} na lista'
            + (
                f' ({repeated} repetida{"s" if repeated != 1 else ""} ignorada{"s" if repeated != 1 else ""}).'
                if repeated
                else '.'
            )
        )
        self.input.delete('1.0', 'end')
        self.save_draft()
        self.update_view()
        return True

    def remove(self):
        r = self.get()
        if not r or self.busy or not self.check_edits():
            return
        index = self.rows.index(r)
        previous = self.rows[:]
        self.rows.remove(r)
        try:
            self.persist()
        except OSError as exc:
            self.rows = previous
            diagnostic(self.home, exc, 'remover receita')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.current = None
        self.recipes.selection_clear()
        self.refresh()
        self.load_editor(None)
        self.update_view()
        name = recipe_title(r['name']) or 'A receita'
        self.toast(f'{name} saiu da lista.', 'undo', action=lambda: self.undo_remove(r, index))

    def undo_remove(self, row, index):
        if self.busy or self.get(row['id']):
            return
        self.rows.insert(min(index, len(self.rows)), row)
        try:
            self.persist()
        except OSError as exc:
            self.rows.remove(row)
            diagnostic(self.home, exc, 'desfazer remoção')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return
        self.refresh()
        self.recipes.selection_set(row['id'])
        self.recipes.see(row['id'])
        self.toast('A receita voltou para a lista.')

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

    def ensure_history_saved(self):
        if not self.history_unsaved:
            return True
        try:
            self.persist()
            return True
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico pendente')
            feedback.show_error(self, 'disk', actions=self.error_actions())
            return False

    def save_history(self):
        if self.busy:
            return
        try:
            self.persist()
            self.toast('Histórico salvo.')
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico manual')
            feedback.show_error(self, 'disk', actions=self.error_actions())

    def open_folder(self):
        p = Path(self.settings['output']).expanduser() / day_name(self.iso)
        try:
            p.mkdir(parents=True, exist_ok=True)
            open_path(p)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta')
            self.inform('Não consegui abrir a pasta', 'Seus documentos deste dia ficam em:\n\n' + str(p))

    def dismiss_summary(self):
        self.summary = None
        self.update_view()

    # --- closing ------------------------------------------------------------
    def close(self):
        if self.busy:
            if getattr(self, 'close_when_idle', False):
                return
            if feedback.ask(
                self,
                'Fechar o programa?',
                'Ainda tem receita sendo buscada. Posso pausar e fechar sozinho assim que ela terminar. Nada do que já foi feito se perde.',
                confirm='Pausar e fechar',
                cancel='Continuar aqui',
            ):
                self.close_when_idle = True
                self.pause()
                self.status.set('Fechando assim que as receitas em andamento terminarem…')
            return
        if self.check_edits() and self.ensure_history_saved():
            self.save_draft()
            self.shutdown()

    def shutdown(self):
        # Cancel pending layout, draft, guide and dialog callbacks before destroying Tk.
        for callback in self.root.tk.splitlist(self.root.tk.call('after', 'info')):
            try:
                self.root.after_cancel(callback)
            except tk.TclError:
                pass
        self.closed = True
        self.root.destroy()
