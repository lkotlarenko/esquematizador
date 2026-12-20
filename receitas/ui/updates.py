"""In-app updates: a quiet daily check and the "Atualização encontrada" window."""

import json
import sys
import threading
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from receitas import __version__
from receitas.errors import RETRY, AppError
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback, present
from receitas.ui.state import AppBase, window
from receitas.update import RELEASES_PAGE, installer
from receitas.update.release import Release, latest_release
from receitas.update.version import is_newer

if TYPE_CHECKING:
    from receitas.ui.app import App

CHECK_EVERY = timedelta(hours=20)
SNOOZE = timedelta(days=1)


class UpdatesMixin(AppBase):
    """Checking for, offering and installing updates; mixed into ``App``."""

    update_dialog: 'UpdateDialog | None' = None

    # --- state -------------------------------------------------------------
    def update_state_path(self) -> Path:
        return self.home / 'update-state.json'

    def update_state(self) -> dict[str, Any]:
        try:
            data = json.loads(self.update_state_path().read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_update_state(self, **changes: Any) -> dict[str, Any]:
        state = dict(self.update_state(), **changes)
        try:
            atomic_json(self.update_state_path(), state)
        except OSError as exc:
            diagnostic(self.home, exc, 'estado de atualização')
        return state

    def update_check_due(self, now: datetime | None = None) -> bool:
        now = now or datetime.now()
        last = self.update_state().get('last_check')
        try:
            return not last or now - datetime.fromisoformat(last) >= CHECK_EVERY
        except ValueError:
            return True

    def snoozed(self, version: str, now: datetime | None = None) -> bool:
        state = self.update_state()
        if state.get('snoozed_version') != version:
            return False
        try:
            return (now or datetime.now()) < datetime.fromisoformat(state.get('snoozed_until', ''))
        except ValueError:
            return False

    # --- checking ------------------------------------------------------------
    def schedule_update_check(self, delay_ms: int = 5000) -> bool:
        """Called once at startup: check quietly in the background, at most once a day."""
        installer.prune_downloads(installer.cache_dir())
        installer.prune_downloads(self.home / 'atualizacao')  # where versions before 3.11 downloaded
        if not self.settings.get('auto_update_check', True) or not installer.is_packaged():
            return False
        if not self.update_check_due():
            return False
        self.root.after(delay_ms, lambda: self.start_update_check(manual=False))
        return True

    def start_update_check(self, manual: bool = True) -> None:
        if getattr(self, 'update_checking', False):
            return
        self.update_checking = True

        def run() -> None:
            try:
                release = latest_release()
                self.events.put(('update_checked', {'release': release, 'manual': manual}))
            except AppError as exc:
                self.events.put(('update_check_failed', {'error': exc, 'manual': manual}))
            except Exception as exc:
                diagnostic(self.home, exc, 'verificar atualização')
                self.events.put(('update_check_failed', {'error': AppError('unexpected'), 'manual': manual}))

        threading.Thread(target=run, daemon=True).start()

    def check_updates_now(self) -> None:
        if not installer.is_packaged():
            if installer.install_kind() == 'source':
                message = (
                    'Esta cópia do programa está rodando direto dos arquivos de desenvolvimento, '
                    'então não se atualiza sozinha.'
                )
            else:
                message = (
                    'Esta cópia do programa não foi instalada pelo instalador, então não consegue se atualizar sozinha. '
                    'Baixe a versão mais recente em ' + RELEASES_PAGE + ' e instale por cima: '
                    'seus ajustes e receitas continuam guardados.'
                )
            self.inform('Atualizações', message + '\n\nVersão atual: ' + __version__)
            return
        self.toast('Procurando atualizações…', 'info')
        self.start_update_check(manual=True)

    def on_update_event(self, kind: str, data: Any) -> None:
        if kind == 'update_checked':
            self.update_checking = False
            self.save_update_state(last_check=datetime.now().isoformat(timespec='seconds'))
            release = data['release']
            if release and is_newer(release.version, __version__):
                if data['manual'] or not self.snoozed(release.version):
                    self.show_update(release)
            elif data['manual']:
                self.toast(f'Você já está com a versão mais nova ({__version__}) ✓')
        elif kind == 'update_check_failed':
            self.update_checking = False
            if data['manual']:
                feedback.show_error(window(self), data['error'], actions={RETRY: self.check_updates_now})
        elif kind == 'update_progress':
            dialog = getattr(self, 'update_dialog', None)
            if dialog:
                dialog.set_progress(*data)
        elif kind == 'update_ready':
            self.finish_update(data)
        elif kind == 'update_failed':
            dialog = getattr(self, 'update_dialog', None)
            if dialog:
                dialog.close()
            if getattr(data, 'detail', '') == 'cancelled by user':
                self.toast('Atualização cancelada. Nada foi alterado.', 'info')
            else:
                feedback.show_error(window(self), data, actions={RETRY: self.check_updates_now})

    def report_failed_update(self, argv: list[str] | None = None) -> bool:
        """Reopened by the Windows installer after an update could not be completed."""
        argv = sys.argv if argv is None else argv
        if installer.UPDATE_CANCELLED_FLAG in argv:
            self.root.after(
                700,
                lambda: self.toast(
                    'A atualização foi cancelada. Você continua com a versão de antes; '
                    'dá para atualizar depois em Configurações → Atualizações.',
                    'info',
                    duration=10000,
                ),
            )
            return True
        if installer.UPDATE_FAILED_FLAG not in argv:
            return False
        i = argv.index(installer.UPDATE_FAILED_FLAG)
        code = argv[i + 1] if i + 1 < len(argv) else '?'
        log = installer.cache_dir() / installer.WINDOWS_LOG
        diagnostic(self.home, AppError('update_failed', detail=f'installer exit {code}'), 'instalador')
        self.root.after(
            700,
            lambda: feedback.show_error(
                window(self),
                AppError(
                    'update_failed', detail=f'instalador terminou com código {code}; registro: {log.name}'
                ),
                actions={RETRY: self.check_updates_now},
            ),
        )
        return True

    def show_update(self, release: Release) -> 'UpdateDialog':
        dialog = self.update_dialog
        if dialog and dialog.window.winfo_exists():
            dialog.window.lift()
            return dialog
        self.update_dialog = UpdateDialog(window(self), release)
        return self.update_dialog

    # --- installing --------------------------------------------------------------
    def begin_update(self, release: Release) -> bool:
        if self.busy:
            self.inform('Espere um pouquinho', 'Termine ou pause a busca de receitas antes de atualizar.')
            return False
        if not self.check_edits() or not self.ensure_history_saved():
            return False
        self.update_cancel = threading.Event()
        work = installer.Installer(
            release,
            installer.install_dir(),
            progress=lambda fraction, text: self.events.put(('update_progress', (fraction, text))),
            cancel=self.update_cancel,
            # Downloads go to the per-user update cache (the program folder may be read-only).
        )
        self.update_installer = work

        def run() -> None:
            try:
                staging = work.prepare()
                self.events.put(('update_ready', staging))
            except AppError as exc:
                self.events.put(('update_failed', exc))
            except Exception as exc:
                diagnostic(self.home, exc, 'atualizar')
                self.events.put(('update_failed', AppError('update_failed', detail=type(exc).__name__)))

        threading.Thread(target=run, daemon=True).start()
        return True

    def finish_update(self, staging: Path) -> None:
        """New version is ready: save everything, hand over to the installer, and close."""
        self.save_draft()
        try:
            self.update_installer.launch_apply(staging)
        except AppError as exc:  # e.g. the Mac disk image couldn't be opened: nothing was changed
            diagnostic(self.home, exc, 'iniciar a instalação')
            self.on_update_event('update_failed', exc)
            return
        except OSError as exc:
            diagnostic(self.home, exc, 'iniciar a instalação')
            self.on_update_event(
                'update_failed', AppError('update_failed', detail='could not start installer')
            )
            return
        self.shutdown()


class UpdateDialog:
    """The "Atualização encontrada" window: what changed, then the download with progress."""

    def __init__(self, app: 'App', release: Release) -> None:
        self.app = app
        self.release = release
        px = app.px
        c = app.colors
        w = tk.Toplevel(app.root)
        self.window = w
        present.prepare(app, w)  # out of sight until ``_show_centered``
        title = 'Atualização encontrada'
        w.title(title)
        w.transient(app.root)
        w.resizable(False, False)
        w.configure(bg=c['bg'])
        outer = ttk.Frame(w, padding=app.space('xl'))
        outer.pack(fill='both', expand=True)
        head = ttk.Frame(outer)
        head.pack(fill='x')
        ttk.Label(head, image=app.icon('download', 34, c['accent'])).pack(side='left', padx=(0, px(14)))
        texts = ttk.Frame(head)
        texts.pack(side='left', fill='x')
        ttk.Label(texts, text=title, style='Title.TLabel').pack(anchor='w')
        ttk.Label(
            texts,
            text=f'A versão {release.version} já está disponível. Você está usando a {__version__}.',
            style='Sub.TLabel',
        ).pack(anchor='w')
        ttk.Label(outer, text='O que mudou', style='Section.TLabel').pack(
            anchor='w', pady=(app.space('lg'), app.space('sm'))
        )
        notes = app.textbox(outer, height=8, readonly=True)  # one inset field, not a card inside a card
        notes.configure(width=56)
        notes.insert('1.0', release.notes)
        notes.configure(state='disabled')
        ttk.Label(
            outer,
            text='Seus ajustes, códigos de acesso e histórico continuam exatamente como estão.',
            style='Small.TLabel',
            wraplength=px(560),
            justify='left',
        ).pack(anchor='w', pady=(px(10), 0))
        self.progress_box = ttk.Frame(outer)
        self.progress_text = tk.StringVar(value='Começando…')
        ttk.Label(self.progress_box, textvariable=self.progress_text, style='Sub.TLabel').pack(anchor='w')
        self.progress = ttk.Progressbar(self.progress_box, maximum=1.0, mode='determinate')
        self.progress.pack(fill='x', pady=(px(6), 0))
        buttons = ttk.Frame(outer)
        buttons.pack(side='bottom', fill='x', pady=(px(20), 0))
        self.now_btn = ttk.Button(
            buttons,
            text='Atualizar agora',
            style='Primary.TButton',
            compound='left',
            command=self.start,
        )
        self.now_btn.configure(image=app.button_icon('download', 18, c['accent_ink']))
        self.now_btn.pack(side='right')
        self.later_btn = ttk.Button(buttons, text='Depois', style='Ghost.TButton', command=self.later)
        self.later_btn.pack(side='right', padx=(0, px(8)))
        w.protocol('WM_DELETE_WINDOW', self.later)
        w.bind('<Escape>', lambda e: self.later())
        feedback._show_centered(app, w)
        self.now_btn.focus_set()

    def start(self) -> None:
        if not self.app.begin_update(self.release):
            return
        self.now_btn.configure(state='disabled')
        self.later_btn.configure(text='Cancelar', command=self.cancel)
        self.progress_box.pack(fill='x', pady=(self.app.px(16), 0))

    def set_progress(self, fraction: float, text: str) -> None:
        if self.window.winfo_exists():
            self.progress['value'] = fraction
            self.progress_text.set(text)

    def cancel(self) -> None:
        cancel = getattr(self.app, 'update_cancel', None)
        if cancel is not None:
            cancel.set()
        self.later_btn.configure(state='disabled')
        self.progress_text.set('Cancelando…')

    def later(self) -> None:
        if self.now_btn.instate(['disabled']):
            self.cancel()
            return
        self.app.save_update_state(
            snoozed_version=self.release.version,
            snoozed_until=(datetime.now() + SNOOZE).isoformat(timespec='seconds'),
        )
        self.close()

    def close(self) -> None:
        if self.window.winfo_exists():
            self.window.destroy()
        self.app.update_dialog = None
