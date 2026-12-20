"""After a batch: the summary card, retrying failed recipes and the daily-limit retry offer."""

import json
import sys
import tkinter as tk
from collections.abc import Callable
from datetime import date
from pathlib import Path

from receitas.domain.review import ATTENTION, LOOK, READY, card_state
from receitas.domain.stats import format_minutes, saved_minutes
from receitas.domain.text import plural, word
from receitas.errors import CHOOSE_FOLDER, OPEN_SETTINGS, OPEN_VIDEO, RETRY, AppError
from receitas.storage.files import atomic_json
from receitas.storage.search import search_days
from receitas.system.desktop import flash_taskbar
from receitas.ui import feedback
from receitas.ui.state import AppBase, Row, window


def time_saved(rows: list[Row]) -> str:
    """ "Você economizou cerca de 18 minutos nesta lista." for the recipes just read ('' if under a minute)."""
    fresh = [r for r in rows if r.get('metrics') and r.get('status') != 'error']
    minutes = sum(saved_minutes(r) for r in fresh)
    if minutes < 1:
        return ''
    return f'Você economizou {format_minutes(minutes)} nesta lista.'


class SummaryMixin(AppBase):
    """After a batch: the summary card, retrying failed recipes, the daily-limit offer."""

    def failed_rows(self) -> list[Row]:
        """Recipes whose search stopped with an error (a document already made is not counted)."""
        return [r for r in self.rows if r['status'] == 'error' and not r.get('file')]

    def retry_failed(self) -> None:
        rows = self.failed_rows()
        if not rows or self.busy:
            return
        self.dismiss_summary()
        self.auto_after_process = self.settings['auto_generate']
        self.start(rows, self.process_worker)

    # --- end-of-batch summary -----------------------------------------------------------
    def batch_summary(self, rows: list[Row]) -> tuple[int, int, int, str]:
        """Plain-language summary of the recipes touched by the batch that just ended."""
        kinds = [card_state(r).kind for r in rows]
        ready, look, need = kinds.count(READY), kinds.count(LOOK), kinds.count(ATTENTION)
        parts = []
        if ready:
            parts.append(plural(ready, 'pronta'))
        if look:
            parts.append(f'{look} para dar uma olhadinha')
        if need:
            parts.append(f'{need} {word(need, "precisa", "precisam")} de você')
        return ready, look, need, ' · '.join(parts)

    def finish_batch(self) -> None:
        stage = self.stage
        touched = [r for r in (self.get(i) for i in getattr(self, 'batch_ids', [])) if r is not None]
        paused = self.stop.is_set()
        ready, look, need, text = self.batch_summary(touched)
        exportable = len(self.exportable())
        notices = self.worker_notices
        self.worker_notices = []
        icon, title, saved = 'check', '', ''
        if paused:
            pending = sum(r['status'] == 'pending' for r in self.rows)
            icon, title = 'pause', 'Busca pausada'
            text = (
                f'{plural(pending, "receita")} ficou na fila. Clique em Buscar receitas para continuar.'
                if pending
                else 'Clique no botão principal quando quiser continuar.'
            )
        elif stage == 'process_worker':
            total = len(touched)
            icon = 'alert' if need else 'check'
            title = f'Pronto! {plural(total, "receita")} {word(total, "buscada")}'
            saved = time_saved(touched)
            self.remember_quota(touched)
            blocked = self.blocked_rows(touched)
            if blocked:
                icon = 'alert'
                n = len(blocked)
                text += (
                    f'\nO YouTube pediu uma pausa, e {plural(n, "receita")} {word(n, "ficou", "ficaram")} '
                    'sem lista por enquanto. Você pode tentar de novo mais tarde ou escrever os ingredientes.'
                )
        elif stage == 'export_worker':
            created = sum(bool(r.get('file')) and r['status'] in ('saved', 'uploaded') for r in touched)
            failed = len(touched) - created
            if not failed:
                self.toast(
                    f'{plural(created, "documento")} {word(created, "criado")} ✓',
                    action=self.open_recipes_folder,
                    action_label='Abrir pasta das receitas',
                )
            else:
                icon, title = (
                    'alert',
                    f'{plural(created, "documento")} {word(created, "criado")}',
                )
                text = f'{failed} não deu certo. Toque na receita para entender o que aconteceu.'
        elif stage == 'upload_worker':
            sent = sum(bool(r.get('uploaded')) for r in touched)
            if sent == len(touched):
                self.toast(
                    f'{plural(sent, "documento")} no Google Drive ✓',
                    action=self.open_recipes_folder,
                    action_label='Abrir no Drive',
                )
            else:
                icon, title = 'alert', 'Alguns documentos não foram para o Drive'
                text = (
                    'O Google Drive se desconectou. Eles continuam salvos no computador: clique em '
                    'Reconectar e enviar, entre na sua conta Google e eles vão em seguida.'
                    if self.disconnected(touched)
                    else 'Eles continuam salvos no computador. Clique em Tentar enviar novamente; '
                    'só os documentos que faltaram vão de novo.'
                )
        elif stage == 'update_worker' and touched and not notices:
            self.toast('Documento atualizado ✓')
        if title:
            self.summary = {  # shown by show_summary
                'icon': icon,
                'title': title,
                'text': text,
                'review': bool(look or need),
                'export': exportable,
                'retry': len(self.failed_rows()) if not paused else 0,
                'resend': len(self.failed_uploads()) if not paused else 0,
                'saved': saved,
                'blocked': [r['id'] for r in self.blocked_rows(touched)] if stage == 'process_worker' else [],
            }
            self.show_summary()
        if stage in ('process_worker', 'export_worker', 'upload_worker') and not paused and touched:
            self.call_attention()
        if stage == 'process_worker' and not paused:
            needing = [r for r in touched if r.get('audio_offer')]
            if needing and self.consent_pending():
                self.root.after_idle(lambda: self.offer_transcription(needing))
        # Problems that affect the whole batch get the full explanation once. YouTube's pause is
        # told on the summary card and on each recipe instead (with what to do), never in a
        # window that pops up: the recipes with their list are fine, and she can go on.
        kinds = [n['kind'] for n in notices if n.get('kind') and n['kind'] != 'youtube_blocked']
        messages = [n['message'] for n in notices if n.get('message') and not n.get('kind')]
        if kinds:
            row = touched[0] if len(touched) == 1 else None
            actions = self.error_actions(row)
            if stage == 'upload_worker':
                actions[RETRY] = self.reupload  # only the documents that didn't go, never a new search
            elif stage == 'export_worker':
                actions[RETRY] = self.export  # the documents not made yet, in the folder chosen now
                actions[CHOOSE_FOLDER] = self.choose_output_folder
                actions.pop(OPEN_SETTINGS, None)
            elif stage == 'update_worker' and row is not None:
                actions[RETRY] = lambda: self.update_again(row['id'])
            self.root.after_idle(lambda: feedback.show_error(window(self), kinds[0], actions=actions))
        elif messages:
            self.root.after_idle(
                lambda: self.inform('Atenção', '\n\n'.join(dict.fromkeys(messages)), icon='alert')
            )

    def call_attention(self) -> bool:
        """When the work finished while she is in another program: blink the taskbar button
        (Windows) or bounce the Dock icon (Mac). Nothing happens while the window has focus."""
        try:
            if self.root.focus_displayof() is not None:
                return False
            if sys.platform == 'win32':
                return flash_taskbar(int(self.root.wm_frame(), 16))
            if sys.platform == 'darwin':
                self.root.wm_attributes('-notify', 1)  # Tk on macOS: bounce the Dock icon
                return True
        except (tk.TclError, ValueError, OSError):
            pass  # only a courtesy: the summary card is there when she comes back
        return False

    def show_summary(self) -> None:
        s = self.summary
        if s is None:
            return
        c = self.colors
        tone = c['attention_ink'] if s['icon'] == 'alert' else c['accent']
        self.summary_icon.configure(image=self.icon(s['icon'], 28, tone))
        self.summary_title.set(s['title'])
        self.summary_text.set(s['text'])
        if s.get('saved'):
            self.summary_saved.configure(text=s['saved'], image=self.icon('clock', 16, c['accent']))
            self.summary_saved.pack(anchor='w', pady=(self.px(6), 0))
        else:
            self.summary_saved.pack_forget()
        self.summary_review_btn.pack_forget()
        self.summary_export_btn.pack_forget()
        if s['export']:
            n = s['export']
            self.summary_export_btn.configure(text=f'Criar {word(n, "documento")} ({n})')
            self.summary_export_btn.pack(side='right', padx=(self.px(8), 0))
        if s['review']:
            self.summary_review_btn.pack(side='right', padx=(self.px(8), 0))
        self.summary_retry_btn.pack_forget()
        if s.get('retry'):
            n = s['retry']
            self.summary_retry_btn.configure(text=f'Tentar de novo as que deram erro ({n})')
            self.summary_retry_btn.pack(side='right', padx=(self.px(8), 0))
        self.summary_explain_btn.pack_forget()
        if s.get('blocked'):
            self.summary_explain_btn.pack(side='right', padx=(self.px(8), 0))
        self.summary_resend_btn.pack_forget()
        if s.get('resend'):
            n = s['resend']
            label = (
                'Reconectar e enviar'
                if self.disconnected(self.failed_uploads())
                else 'Tentar enviar novamente'
            )
            self.summary_resend_btn.configure(text=f'{label} ({n})')
            self.summary_resend_btn.pack(side='right', padx=(self.px(8), 0))
        # The words go last: the packer gives the buttons their room first, the words wrap.
        self.summary_texts.pack_forget()
        self.summary_texts.pack(side='left', fill='x', expand=True)
        self.update_view()

    # --- YouTube's pause -----------------------------------------------------------------
    @staticmethod
    def blocked_rows(rows: list[Row]) -> list[Row]:
        """Recipes left without a list because YouTube asked for a pause."""
        return [
            r
            for r in rows
            if 'youtube_blocked' in r.get('issues', []) and not str(r.get('ingredients', '')).strip()
        ]

    def explain_blocked(self, vids: list[str] | None = None) -> None:
        """The full explanation (with "Copiar detalhes"), for the recipes of the last search."""
        ids = vids if vids is not None else list((self.summary or {}).get('blocked') or [])
        rows = [r for r in (self.get(i) for i in ids) if r is not None] or self.blocked_rows(self.rows)
        details = '; '.join(
            dict.fromkeys(f'{r["id"]}: {r.get("listen_detail") or "sem detalhes"}' for r in rows)
        )

        def again() -> None:
            waiting = [r for r in self.blocked_rows(rows) if not r.get('file')]
            if waiting and not self.busy:
                self.dismiss_summary()
                self.start(waiting, self.process_worker)

        actions: dict[str, Callable[[], object]] = {RETRY: again}
        if rows:
            actions[OPEN_VIDEO] = lambda: self.video(rows[0]['id'])
        feedback.show_error(window(self), AppError('youtube_blocked', detail=details), actions=actions)

    # --- daily limit -------------------------------------------------------------------
    def quota_state_path(self) -> Path:
        return self.home / 'limite-diario.json'

    def remember_quota(self, rows: list[Row]) -> None:
        """When the daily limit stopped some recipes, offer to retry them once it has renewed."""
        stopped = [r['id'] for r in rows if r.get('error_kind') == 'quota']
        if stopped:
            try:
                atomic_json(
                    self.quota_state_path(),
                    {'when': date.today().isoformat(), 'day': self.iso, 'ids': stopped},
                )
            except OSError:
                pass

    def offer_quota_retry(self, today: str | None = None) -> bool:
        """At startup: the limit renews every day, so yesterday's stopped recipes can go again."""
        path = self.quota_state_path()
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
            when, day, ids = state['when'], state['day'], set(state['ids'])
        except (OSError, ValueError, KeyError, TypeError):
            return False
        if (today or date.today().isoformat()) <= when:
            return False
        try:
            path.unlink()
        except OSError:
            pass
        n = len(ids)

        def retry() -> None:
            if self.iso != day:
                self.change_day(day)
            rows = [r for r in self.failed_rows() if r['id'] in ids]
            if rows and not self.busy:
                self.start(rows, self.process_worker)

        self.toast(
            f'O limite de uso renovou. Quer tentar de novo {"as " + str(n) + " receitas" if n != 1 else "a receita"} que parou?',
            'info',
            action=retry,
            action_label='Tentar de novo',
        )
        return True

    # --- reminder of recipes waiting -------------------------------------------------
    def waiting_from_earlier_days(self, today: str | None = None) -> list[tuple[str, Row]]:
        """Recipes from the last week that still wait for her review (no document yet)."""
        today = today or date.today().isoformat()
        waiting = []
        for iso, row in search_days(self.home, '', today=today, recent_days=8):
            if iso >= today or row.get('file') or row.get('approved'):
                continue
            if (
                row.get('status') in ('review', 'grounded', 'error')
                and row.get('extraction_status') != 'pending'
            ):
                waiting.append((iso, row))
        return waiting

    def remind_waiting(self, today: str | None = None) -> bool:
        """Once a day, a gentle note about recipes from earlier days still waiting.

        Off unless she turns it on (Configurações → Rotina), and never in automatic mode,
        where documents are created without waiting for her review.
        """
        if not self.settings.get('remind_waiting', False) or self.settings.get('auto_generate'):
            return False
        today = today or date.today().isoformat()
        marker = self.home / 'lembrete.json'
        try:
            if json.loads(marker.read_text(encoding='utf-8')).get('shown') == today:
                return False
        except (OSError, ValueError, AttributeError):
            pass
        waiting = self.waiting_from_earlier_days(today)
        if not waiting:
            return False
        try:
            atomic_json(marker, {'shown': today})
        except OSError:
            pass
        n = len(waiting)
        newest = waiting[0][0]

        def show() -> None:
            if not self.busy:
                self.change_day(newest)

        self.toast(
            f'{plural(n, "receita")} de dias anteriores ainda {word(n, "espera", "esperam")} sua conferência.',
            'info',
            action=show,
            action_label='Ver',
        )
        return True
