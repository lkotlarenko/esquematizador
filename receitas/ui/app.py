"""Main window: startup, recipe list state, controls and closing.

The other parts of the window live in mixins: ``theme/`` (looks), ``layout.py`` (building it),
``history.py`` (days), ``review.py`` (the review panel), ``workers/`` (background jobs and the event
pump), ``summary.py``, ``stats_window.py``, ``settings/``, ``templates/`` (the template editor),
``listening.py``, ``clipboard.py``, ``updates.py`` and ``dialogs.py``. See ARCHITECTURE.md.
"""

import queue
import threading
import tkinter as tk
from collections.abc import Callable, Iterable
from datetime import date
from pathlib import Path
from typing import Any

from receitas.config.store import ConfigStore, app_home
from receitas.config.validation import effective_keys
from receitas.documents.formatting import recipe_title
from receitas.domain import seasons
from receitas.domain.parsing import left_out, parse_email
from receitas.domain.review import ATTENTION, CardState, card_state, eligible_for_export
from receitas.domain.text import plural, word
from receitas.errors import (
    CHOOSE_DRIVE_FOLDER,
    CHOOSE_FOLDER,
    FIX_GROQ,
    FIX_YOUTUBE,
    OPEN_AI,
    OPEN_DATA,
    OPEN_DRIVE,
    OPEN_KEYS,
    OPEN_SETTINGS,
    OPEN_VIDEO,
    RECONNECT_DRIVE,
    RETRY,
)
from receitas.services.drive import recipes_location
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_path, open_url
from receitas.ui import feedback, scrolling, window_size
from receitas.ui.approvals import ApprovalsMixin
from receitas.ui.backup import BackupMixin
from receitas.ui.cards import ThumbnailCache, thumbnail_photo
from receitas.ui.clipboard import ClipboardMixin
from receitas.ui.dialogs import Extras
from receitas.ui.drive_retry import DriveRetryMixin
from receitas.ui.earlier import EarlierMixin
from receitas.ui.fixes import FixesMixin
from receitas.ui.history import DAY_CHECK_MS, HistoryMixin
from receitas.ui.layout import LayoutMixin
from receitas.ui.listening import ListeningMixin
from receitas.ui.motion import Motion
from receitas.ui.ready_folder import ReadyFolderMixin
from receitas.ui.review import ReviewMixin
from receitas.ui.settings import SettingsMixin
from receitas.ui.state import Row, window
from receitas.ui.stats_window import StatsMixin
from receitas.ui.summary import SummaryMixin
from receitas.ui.templates import TemplatesMixin
from receitas.ui.theme import BG, ThemeMixin
from receitas.ui.updates import UpdatesMixin
from receitas.ui.workers import WorkersMixin

APP_HOME = app_home()


LEFT_OUT_KINDS = {
    'playlist': 'uma playlist',
    'clip': 'um trecho (clip)',
    'channel': 'um canal',
    'other': 'uma página do YouTube',
}


def left_out_note(skipped: list[tuple[str, str]]) -> str:
    """The calm note for links left in the box (a playlist, a clip…) after the others were added."""
    if len(skipped) == 1:
        what = LEFT_OUT_KINDS.get(skipped[0][1], LEFT_OUT_KINDS['other'])
        return (
            f'Um link ficou na caixa: ele leva a {what}, não ao vídeo de uma receita. '
            'Abra no YouTube, clique no vídeo e copie o link dele.'
        )
    return (
        f'{len(skipped)} links ficaram na caixa: eles levam a playlists, canais ou trechos, não ao vídeo '
        'de uma receita. Abra no YouTube, clique no vídeo e copie o link dele.'
    )


class App(
    ThemeMixin,
    LayoutMixin,
    HistoryMixin,
    EarlierMixin,
    ApprovalsMixin,
    BackupMixin,
    ReadyFolderMixin,
    DriveRetryMixin,
    FixesMixin,
    ReviewMixin,
    WorkersMixin,
    SummaryMixin,
    StatsMixin,
    SettingsMixin,
    TemplatesMixin,
    ListeningMixin,
    ClipboardMixin,
    UpdatesMixin,
    Extras,
):
    """The main window. Each mixin adds one area; this class holds the shared state and startup.

    See ARCHITECTURE.md for the list of mixins and the threading rules.
    """

    def __init__(self, root: tk.Tk, home: Path | str | None = None) -> None:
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
        self.wave_created = 0  # new documents in the batch running now (ui/ready_folder.py)
        self.last_ready_open = None
        self.today_iso = self.iso  # the real date the app last saw (see watch_day)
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
        self.motion = Motion(root, lambda: self.settings.get('reduce_motion', False))
        scrolling.install(root)
        self.text_widgets = []
        self.compact_layout = None
        self.tight_review = None
        self.completed_count = 0
        self.summary = None
        self.active_ids = set()
        self.steps = {}  # recipe id -> what is happening right now (shown on its card)
        self.last_error = None
        self.thumbs = ThumbnailCache(
            self.home / 'thumbs',
            lambda vid: self.events.put(('thumb', vid)),
            enabled=self.settings.get('show_thumbnails', True),
        )
        self.thumbs.clean_leftovers()
        root.title('Esquematizador de Receitas')
        root.geometry(
            f'{min(1240, root.winfo_screenwidth() - 60)}x{min(840, root.winfo_screenheight() - 60)}'
        )
        root.minsize(760, 560)
        window_size.apply(root, self.settings.get('window_geometry', ''), 760, 560)  # as she left it
        root.configure(bg=BG)
        self.style()
        self.install_icon()  # in the theme's colours
        self.build()
        self.season_day_key = seasons.season()
        self.show_season()
        self.root.after(15 * 60 * 1000, self.watch_season)
        self.root.after(DAY_CHECK_MS, self.watch_day)
        self.load_day()
        self.update_mode()
        self.adjust_access_size()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll_id = root.after(80, self.poll)
        self.anim_id = root.after(60, self.animate)
        root.after(5000, self.watch_system_theme)
        self.draft_id = None
        self.restore_draft()
        self.input.bind('<<Modified>>', self.draft_changed, add='+')
        self.input.edit_modified(False)
        self.update_placeholder()
        self.show_recovery()

    def toaster_ready(self) -> None:
        self.toaster = feedback.Toaster(window(self))

    def toast(
        self,
        text: str,
        kind: str = 'success',
        action: Callable[[], object] | None = None,
        action_label: str = 'Desfazer',
        duration: int | None = None,
    ) -> dict[str, Any]:
        """A short message at the bottom of the window; returns its record (tests read it)."""
        return self.toaster.show(text, kind, action=action, action_label=action_label, duration=duration)

    def inform(self, title: str, message: str, icon: str = 'help') -> None:
        feedback.choose(window(self), title, message, [('Entendi', True, 'primary')], icon=icon, escape=True)

    def error_actions(self, row: Row | None = None) -> dict[str, Callable[..., object]]:
        """Buttons the friendly error window can offer, wired to the right places.

        The fixes ("Reconectar Google Drive agora", "Corrigir código agora", "Escolher pasta
        agora") repair the problem right there and then run RETRY, when there is one."""
        actions: dict[str, Callable[..., object]] = {
            OPEN_SETTINGS: lambda: self.settings_window('routine'),
            OPEN_KEYS: lambda: self.settings_window('keys'),
            OPEN_AI: lambda: self.settings_window('ai'),
            OPEN_DRIVE: lambda: self.settings_window('drive'),
            OPEN_DATA: self.open_data_folder,
            RECONNECT_DRIVE: self.reconnect_drive,
            FIX_YOUTUBE: lambda then=None: self.fix_code('YOUTUBE_API_KEY', then),
            FIX_GROQ: lambda then=None: self.fix_code('GROQ_API_KEY', then),
            CHOOSE_DRIVE_FOLDER: self.choose_drive_folder,
        }
        if row is not None:
            if row.get('status') == 'upload_error':
                actions[RETRY] = lambda: self.reupload([row])  # only the file, never a new search
            elif row.get('status') == 'save_error':
                actions[RETRY] = lambda: self.export_one(row['id'])
                # The documents' folder is the one to change here (not the program's own folder).
                actions[CHOOSE_FOLDER] = self.choose_output_folder
                actions.pop(OPEN_SETTINGS)
            else:
                actions[RETRY] = lambda: self.retry(row['id'], confirm=False)
            actions[OPEN_VIDEO] = lambda: self.video(row['id'])
        return actions

    def open_selected_document(self, vid: str | None) -> None:
        if vid and vid == self.current:
            r = self.get(vid)
            if r and r.get('file'):
                self.open_document()
            elif r and card_state(r).kind == ATTENTION:
                self.show_note()

    def open_data_folder(self) -> None:
        try:
            open_path(self.home)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta de dados')
            self.inform('Pasta de dados', 'Seus dados ficam nesta pasta:\n\n' + str(self.home))

    # --- cards -----------------------------------------------------------------
    def card_view(self, r: Row) -> tuple[str, str, str, CardState, Any]:
        working = self.busy and r['id'] in self.active_ids
        state = card_state(r, working)
        if working and r['id'] in self.steps:
            state = CardState(state.kind, self.steps[r['id']])  # e.g. "Ouvindo o vídeo…"
        title = recipe_title(r['name']) or recipe_title(r.get('video_title', '')) or 'Receita sem nome'
        channel = r['channel'] or 'Canal ainda não consultado'
        return r['id'], title, channel, state, thumbnail_photo(self, self.thumbs, r['id'])

    def refresh(self, ids: Iterable[str] | None = None) -> None:
        """Bring the cards up to date; with ``ids``, only those cards (the list itself is unchanged)."""
        self.refresh_count = getattr(self, 'refresh_count', 0) + 1
        if ids is not None and self.recipes.order == [r['id'] for r in self.rows]:
            for r in self.rows:
                if r['id'] in ids and r['id'] in self.recipes.cards:
                    self.recipes.cards[r['id']].show(*self.card_view(r)[1:])
        else:
            self.recipes.sync([self.card_view(r) for r in self.rows])
        self.update_counts()
        self.update_controls()

    def update_counts(self) -> None:
        total = len(self.rows)
        need = sum(card_state(r).kind == ATTENTION for r in self.rows)
        text = f'{total}'
        if need:
            text += f' · {need} {word(need, "precisa", "precisam")} de você'
        if self.counts.get() != text:
            self.counts.set(text)

    def update_mode(self) -> None:
        auto = self.settings['auto_generate']
        missing = not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'))
        self.mode_text.set(
            'Falta colocar os códigos de acesso: abra Configurações → Códigos de acesso.'
            if missing
            else 'Modo automático: os documentos são criados sozinhos.'
            if auto
            else 'Você confere cada receita antes de criar o documento.'
        )
        self.runbtn.configure(text='Buscar e criar documentos' if auto else 'Buscar receitas')
        self.update_controls()

    def exportable(self) -> list[Row]:
        return [r for r in self.rows if eligible_for_export(r, self.settings['auto_generate'])]

    def update_controls(self) -> None:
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
        self.printbtn.pack_forget()
        if row and row.get('file'):
            self.docbtn.pack(side='left')
            self.printbtn.pack(side='left', padx=(self.px(4), 0))
        if ready:
            n = len(ready)
            self.exportbtn.configure(text=f'Criar {word(n, "documento")} ({n})')
            if not self.exportbtn.winfo_manager():
                self.exportbtn.pack(side='right')
        else:
            self.exportbtn.pack_forget()
        # Once there is something to look at, the way to the documents is one click away
        # (on very short windows it stays in the ⋯ menu, so the list keeps its room).
        height = self.root.winfo_height()
        roomy = height <= 1 or height >= self.px(520)
        if roomy and any(r.get('file') for r in self.rows):
            if not self.folderbtn.winfo_manager():
                self.folderbtn.pack(side='right', padx=(0, self.px(8)))
        else:
            self.folderbtn.pack_forget()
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
        menu_state['approveall'] = not self.busy and bool(self.ready_rows())
        menu_state['repeats'] = not self.busy and bool(self.repeated_rows())
        menu_state['resend'] = not self.busy and bool(self.failed_uploads())
        for key, enabled in menu_state.items():
            self.menu.entryconfigure(self.menu_actions[key], state='normal' if enabled else 'disabled')
        for key in ('pdf', 'print'):
            self.extra_menu.entryconfigure(
                self.extra_actions[key], state='normal' if row and row.get('file') else 'disabled'
            )
        self.ingredients.configure(state='normal' if row else 'disabled')

    def update_notebox(self, r: Row | None) -> None:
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
        self.resendbtn.configure(style=f'{tone}.TButton')
        self.note.set(state.explanation)
        explain = state.kind in ('attention', 'look') and (r.get('error_kind') or r.get('note'))
        if explain and not self.detailsbtn.winfo_manager():
            # Before the note: the packer gives the button its room first, so it is never cut.
            self.detailsbtn.pack(side='right', anchor='n', padx=(self.px(8), 0), before=self.note_label)
        elif not explain:
            self.detailsbtn.pack_forget()
        self.update_resend(r)
        self.fit_note()  # the buttons beside the note may have changed
        self.update_recovery(r, state.kind)
        self.update_earlier(r)

    def update_recovery(self, r: Row, kind: str) -> None:
        """A recipe left without a list: try again, open the video, or write the list here."""
        missing = (
            kind == 'attention'
            and r.get('status') not in ('pending', 'processing', 'error')
            and not r.get('file')
            and not str(r.get('ingredients', '')).strip()
            # On a short window during a search there is no room for the row (nothing to do with it
            # yet, either): it comes back whole when the search ends, never as a sliver.
            and not (self.busy and self.compact_layout and self.tight_review)
        )
        if missing:
            heard = bool({'youtube_blocked', 'transcript_unavailable'} & set(r.get('issues', [])))
            label = 'Tentar ouvir de novo' if heard else 'Buscar de novo'
            if self.listen_again_btn.cget('text') != label:
                self.listen_again_btn.configure(text=label)
            if not self.recovery.winfo_manager():
                self.recovery.pack(fill='x', pady=(0, self.px(12)), after=self.notebox)
        elif self.recovery.winfo_manager():
            self.recovery.pack_forget()

    def get(self, vid: str | None = None) -> Row | None:
        return next((r for r in self.rows if r['id'] == (vid or self.current)), None)

    # --- adding and removing -------------------------------------------------------
    def paste(self) -> None:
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
            f'Encontrei {plural(found, "link")} de vídeo. Agora é só clicar em {self.runbtn.cget("text")}.'
            if found
            else 'Não encontrei links de vídeos do YouTube no texto colado.'
        )

    def add(self) -> bool:
        pasted = self.input.get('1.0', 'end')
        new, dup = parse_email(pasted)
        skipped = left_out(pasted)  # a playlist, a channel or a clip: never lost silently
        known = {r['id'] for r in self.rows}
        fresh = [r for r in new if r['id'] not in known]
        if not new:
            if skipped:
                feedback.show_error(window(self), 'links_not_videos')
                return False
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
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return False
        self.summary = None
        self.refresh()
        self.check_earlier(fresh)  # made on an earlier day? (in the background)
        repeated = dup + len(new) - len(fresh)
        self.status.set(
            f'{plural(len(fresh), "receita")} {word(len(fresh), "nova")} na lista'
            + (f' ({plural(repeated, "repetida")} {word(repeated, "ignorada")}).' if repeated else '.')
        )
        self.input.delete('1.0', 'end')
        if skipped:
            # They stay in the box so she can look at them; the rest of the e-mail was added.
            self.input.insert('1.0', '\n'.join(link for link, _ in skipped))
            self.toast(left_out_note(skipped), 'info', duration=14000)
        self.save_draft()
        self.update_view()
        return True

    def remove(self) -> None:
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
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.current = None
        self.recipes.selection_clear()
        self.refresh()
        self.load_editor(None)
        self.update_view()
        name = recipe_title(r['name']) or 'A receita'
        self.toast(f'{name} saiu da lista.', 'undo', action=lambda: self.undo_remove(r, index))

    def undo_remove(self, row: Row, index: int) -> None:
        if self.busy or self.get(row['id']):
            return
        self.rows.insert(min(index, len(self.rows)), row)
        try:
            self.persist()
        except OSError as exc:
            self.rows.remove(row)
            diagnostic(self.home, exc, 'desfazer remoção')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
            return
        self.refresh()
        self.recipes.selection_set(row['id'])
        self.recipes.see(row['id'])
        self.toast('A receita voltou para a lista.')

    def open_recipes_folder(self) -> str:
        """Where the documents are: Google Drive on the web when Drive is used, else this computer."""
        web, local = recipes_location(self.settings, self.home, self.iso)
        if web:
            if open_url(web):
                self.toast(
                    'Abri o Google Drive no navegador ♡',
                    action=lambda: self.open_local_folder(local),
                    action_label='Abrir no computador',
                )
                return 'web'
        self.open_local_folder(local)
        return 'local'

    def open_link(self, url: str) -> bool:
        """Open a web page; if no browser opens, copy the address and say how to paste it."""
        if open_url(url):
            return True
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
        except tk.TclError:
            pass
        self.inform(
            'Não consegui abrir o navegador',
            'Copiei o endereço para você. Abra o navegador de internet (Chrome, Edge…), clique na barra de endereço lá em cima e aperte Ctrl+V.',
        )
        return False

    def open_local_folder(self, path: Path | str) -> None:
        path = Path(path)
        try:
            path.mkdir(parents=True, exist_ok=True)
            open_path(path)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta')
            self.inform('Não consegui abrir a pasta', 'Seus documentos ficam em:\n\n' + str(path))

    def dismiss_summary(self) -> None:
        self.summary = None
        self.update_view()

    # --- closing ------------------------------------------------------------
    def close(self) -> None:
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

    def remember_window_size(self) -> None:
        """Keep the window's size and place for next time (only that setting changes)."""
        geometry = window_size.current(self.root)
        if not geometry or geometry == self.settings.get('window_geometry'):
            return
        settings = dict(self.settings, window_geometry=geometry)
        try:
            self.store.save(settings, self.local_keys)
            self.settings = settings
        except OSError as exc:
            diagnostic(self.home, exc, 'tamanho da janela')

    def shutdown(self) -> None:
        # Cancel pending layout, draft, guide and dialog callbacks before destroying Tk.
        for callback in self.root.tk.splitlist(self.root.tk.call('after', 'info')):
            try:
                # Plain Tcl cancel: the Python callbacks are cleaned up by their own windows on destroy
                # (after_cancel here would delete them a second time for timers of other windows).
                self.root.tk.call('after', 'cancel', callback)
            except tk.TclError:
                pass
        self.remember_window_size()
        self.closed = True
        if getattr(self, 'thumbs', None) is not None:
            self.thumbs.shutdown()
        self.root.destroy()
