"""Days and their history: loading, saving, drafts, clearing and restoring the list."""

import tkinter as tk
from datetime import date, datetime
from pathlib import Path

from receitas.domain.review import ATTENTION, card_state
from receitas.domain.text import plural
from receitas.storage import index
from receitas.storage.files import atomic_json, atomic_json_if_changed, atomic_text
from receitas.storage.recovery import clean_cleared, clean_draft, diagnostic, load_recoverable, load_rows
from receitas.ui import feedback
from receitas.ui.cards import forget_thumbnails
from receitas.ui.state import AppBase, window

DAY_CHECK_MS = 60 * 1000  # how often the real date is checked (watch_day)


class HistoryMixin(AppBase):
    """Days of recipes: loading and saving, drafts, "Limpar lista" and its undo; mixed into ``App``."""

    def choose_date(self) -> None:
        self.calendar_window()

    # --- clearing and restoring -------------------------------------------
    def clear_list(self) -> None:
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
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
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
        # Back to the welcome screen right away. (Before 3.10 nothing re-laid the screen out here, so
        # the empty list stayed until something else, such as resizing the window, did.)
        self.update_view()
        self.status.set('Lista limpa. Os documentos continuam salvos.')
        what = plural(count, 'receita') if count else 'Os links'
        self.toast(f'{what} saíram da lista.', 'undo', action=self.restore_list)

    def restore_list(self) -> None:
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
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.load_day()
        self.input.insert('1.0', data.get('input', ''))
        self.save_draft()
        self.update_placeholder()
        self.toast('A lista voltou.')

    def show_recovery(self) -> None:
        if self.recovery_notices:
            notices = '\n\n'.join(self.recovery_notices)
            self.recovery_notices.clear()
            self.root.after_idle(lambda: self.inform('Recuperei seus dados', notices, icon='alert'))

    # --- drafts and history ------------------------------------------------
    def draft_path(self) -> Path:
        return self.home / 'drafts' / f'{self.iso}.json'

    def save_draft(self) -> bool:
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

    def draft_changed(self, _: object = None) -> None:
        if not self.input.edit_modified():
            return
        self.input.edit_modified(False)
        if self.draft_id is not None:
            self.root.after_cancel(self.draft_id)
        self.draft_id = self.root.after(500, self.save_draft)

    def restore_draft(self) -> None:
        draft = load_recoverable(self.draft_path(), '', clean_draft, self.recovery_notices)
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', draft)

    def statefile(self) -> Path:
        return self.home / 'days' / (self.iso + '.json')

    def persist(self) -> None:
        changed = atomic_json_if_changed(self.statefile(), self.rows, write=atomic_json)
        self.history_unsaved = False
        if changed:
            index.refresh(self.home, self.iso, self.rows)  # search and statistics read this summary

    def today(self) -> None:
        if self.busy:
            return
        self.change_day(date.today().isoformat())

    # --- days ----------------------------------------------------------------
    def load_day(self) -> None:
        self.rows = load_rows(self.statefile(), self.recovery_notices)
        forget_thumbnails(self, {r['id'] for r in self.rows})  # other days' pictures leave memory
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
        self.status.set(f'{plural(count, "receita")} neste dia.' if count else 'Tudo pronto para começar ♡')
        self.completed_count = 0
        self.progress['value'] = 0
        self.update_controls()
        self.update_view()

    def watch_day(self, today: str | None = None) -> None:
        """Once a minute: follow the real date when it changes while she is on "today".

        Left open overnight, the app used to keep filing new recipes under yesterday. Now, if she
        was looking at today and nothing is running, it moves to the new day (any text waiting in
        the paste box comes along) and says so. A day she picked herself is never changed, and a
        search, an unsaved edit or an open window is never interrupted (it tries again a minute later).
        """
        if getattr(self, 'closed', False):
            return
        today = today or date.today().isoformat()
        previous = getattr(self, 'today_iso', self.iso)
        if today != previous:
            if self.iso != previous:
                self.today_iso = today  # another day chosen on purpose: leave it alone
            elif self.day_change_allowed():
                text = self.input.get('1.0', 'end-1c')
                self.input.delete('1.0', 'end')
                self.change_day(today)
                if self.iso == today:
                    self.today_iso = today
                    if text.strip():
                        self.input.insert('1.0', text)
                        self.save_draft()
                    self.update_placeholder()
                    self.toast(
                        'Começou um novo dia; as receitas de ontem continuam salvas em ontem.',
                        'info',
                        action=lambda: self.change_day(previous),
                        action_label='Ver ontem',
                        duration=12000,
                    )
                elif text:
                    self.input.insert('1.0', text)
        try:
            self.root.after(DAY_CHECK_MS, self.watch_day)
        except tk.TclError:
            pass

    def day_change_allowed(self) -> bool:
        """Nothing would be interrupted: no search, no unsaved edit in the review, no window on top.

        A recipe that is only selected doesn't hold the day back (3.12 waited for no selection,
        but opening a day selects the first card that needs her, so the new day rarely came).
        """
        if self.busy or self.editor_dirty:
            return False
        try:
            return self.root.grab_current() is None
        except tk.TclError:
            return False

    def change_day(self, target: str) -> None:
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
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.iso = target
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', next_draft)
        self.load_day()
        self.show_recovery()

    def ensure_history_saved(self) -> bool:
        if not self.history_unsaved:
            return True
        try:
            self.persist()
            return True
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico pendente')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return False

    def save_history(self) -> None:
        if self.busy:
            return
        try:
            self.persist()
            self.toast('Histórico salvo.')
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico manual')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
