"""In-app updates: a quiet daily check and the "Atualização encontrada" window."""

import json
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime, timedelta
from tkinter import ttk

from receitas import __version__
from receitas.errors import RETRY, AppError
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.update import RELEASES_PAGE, installer
from receitas.update.release import latest_release
from receitas.update.version import is_newer

CHECK_EVERY = timedelta(hours=20)
MIGRATION_NOTES = (
    '• Atalhos no Menu Iniciar e na Área de Trabalho.\n'
    '• Atualizações mais simples, sem janelas pretas.\n'
    '• Para remover, é só usar Configurações do Windows → Aplicativos.\n'
    '• Seus ajustes, chaves e receitas continuam exatamente iguais.\n\n'
    'Depois, a pasta antiga do programa pode ser apagada com tranquilidade.'
)
SNOOZE = timedelta(days=1)


class UpdatesMixin:
    # --- state -------------------------------------------------------------
    def update_state_path(self):
        return self.home / 'update-state.json'

    def update_state(self):
        try:
            data = json.loads(self.update_state_path().read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_update_state(self, **changes):
        state = dict(self.update_state(), **changes)
        try:
            atomic_json(self.update_state_path(), state)
        except OSError as exc:
            diagnostic(self.home, exc, 'estado de atualização')
        return state

    def update_check_due(self, now=None):
        now = now or datetime.now()
        last = self.update_state().get('last_check')
        try:
            return not last or now - datetime.fromisoformat(last) >= CHECK_EVERY
        except ValueError:
            return True

    def snoozed(self, version, now=None):
        state = self.update_state()
        if state.get('snoozed_version') != version:
            return False
        try:
            return (now or datetime.now()) < datetime.fromisoformat(state.get('snoozed_until', ''))
        except ValueError:
            return False

    # --- checking ------------------------------------------------------------
    def schedule_update_check(self, delay_ms=5000):
        """Called once at startup: check quietly in the background, at most once a day."""
        installer.prune_downloads(self.home / 'atualizacao')
        if not self.settings.get('auto_update_check', True) or not installer.is_packaged():
            return False
        if not self.update_check_due():
            return False
        self.root.after(delay_ms, lambda: self.start_update_check(manual=False))
        return True

    def start_update_check(self, manual=True):
        if getattr(self, 'update_checking', False):
            return
        self.update_checking = True

        def run():
            try:
                release = latest_release()
                self.events.put(('update_checked', {'release': release, 'manual': manual}))
            except AppError as exc:
                self.events.put(('update_check_failed', {'error': exc, 'manual': manual}))
            except Exception as exc:
                diagnostic(self.home, exc, 'verificar atualização')
                self.events.put(('update_check_failed', {'error': AppError('unexpected'), 'manual': manual}))

        threading.Thread(target=run, daemon=True).start()

    def check_updates_now(self):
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

    def on_update_event(self, kind, data):
        if kind == 'update_checked':
            self.update_checking = False
            self.save_update_state(last_check=datetime.now().isoformat(timespec='seconds'))
            release = data['release']
            if release and is_newer(release.version, __version__):
                if data['manual'] or not self.snoozed(release.version):
                    self.show_update(release)
            elif release and self.migration_available(release):
                if data['manual'] or not self.update_state().get('migration_later'):
                    self.show_update(release, migration=True)
            elif data['manual']:
                self.toast(f'Você já está com a versão mais nova ({__version__}) ✓')
        elif kind == 'update_check_failed':
            self.update_checking = False
            if data['manual']:
                feedback.show_error(self, data['error'], actions={RETRY: self.check_updates_now})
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
                feedback.show_error(self, data, actions={RETRY: self.check_updates_now})

    def report_failed_update(self, argv=None):
        """Opened again by the Windows update helper after the installer failed."""
        argv = sys.argv if argv is None else argv
        if installer.UPDATE_FAILED_FLAG not in argv:
            return False
        i = argv.index(installer.UPDATE_FAILED_FLAG)
        code = argv[i + 1] if i + 1 < len(argv) else '?'
        log = self.home / 'atualizacao' / installer.WINDOWS_LOG
        diagnostic(self.home, AppError('update_failed', detail=f'installer exit {code}'), 'instalador')
        self.root.after(
            700,
            lambda: feedback.show_error(
                self,
                AppError(
                    'update_failed', detail=f'instalador terminou com código {code}; registro: {log.name}'
                ),
                actions={RETRY: self.check_updates_now},
            ),
        )
        return True

    def needs_manual_download(self, release):
        """True for a copy that has no matching file in this release (ZIP copies on Mac/Linux)."""
        kind = installer.install_kind()
        return kind == 'pyz' and release.asset_for('pyz') is None and not self.migration_available(release)

    def migration_available(self, release):
        """Older Windows ZIP copies can move to the real installer ("Nova forma de instalar")."""
        return (
            installer.install_kind() == 'pyz'
            and sys.platform.startswith('win')
            and release.asset_for('windows') is not None
        )

    def show_update(self, release, migration=False):
        dialog = getattr(self, 'update_dialog', None)
        if dialog and dialog.window.winfo_exists():
            dialog.window.lift()
            return dialog
        self.update_dialog = UpdateDialog(self, release, migration=migration)
        return self.update_dialog

    # --- installing --------------------------------------------------------------
    def begin_update(self, release):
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
            # Downloads go to the user's data folder (the program folder may be read-only).
            work_dir=self.home / 'atualizacao',
        )
        self.update_installer = work

        def run():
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

    def finish_update(self, staging):
        """New version is ready: save everything, start the swap, and close."""
        self.save_draft()
        try:
            self.update_installer.launch_apply(staging)
        except OSError as exc:
            diagnostic(self.home, exc, 'iniciar troca de versão')
            self.on_update_event('update_failed', AppError('update_failed', detail='could not start swap'))
            return
        self.shutdown()


class UpdateDialog:
    def __init__(self, app, release, migration=False):
        self.app = app
        self.release = release
        px = app.px
        c = app.colors
        w = tk.Toplevel(app.root)
        self.window = w
        self.migration = migration
        # A ZIP copy on Mac or Linux can't update itself since 3.3 (no ZIP in the release).
        self.manual = not migration and app.needs_manual_download(release)
        title = 'Nova forma de instalar' if migration else 'Atualização encontrada'
        w.title(title)
        w.transient(app.root)
        w.resizable(False, False)
        w.configure(bg=c['bg'])
        outer = ttk.Frame(w, padding=px(28))
        outer.pack(fill='both', expand=True)
        head = ttk.Frame(outer)
        head.pack(fill='x')
        ttk.Label(head, image=app.icon('download', 34, c['accent'])).pack(side='left', padx=(0, px(14)))
        texts = ttk.Frame(head)
        texts.pack(side='left', fill='x')
        ttk.Label(texts, text=title, style='Title.TLabel').pack(anchor='w')
        ttk.Label(
            texts,
            text=(
                'Agora o Esquematizador tem um instalador de verdade.'
                if migration
                else f'A versão {release.version} já está disponível. Você está usando a {__version__}.'
            ),
            style='Sub.TLabel',
        ).pack(anchor='w')
        ttk.Label(outer, text='O que muda' if migration else 'O que mudou', style='Section.TLabel').pack(
            anchor='w', pady=(px(18), px(6))
        )
        notes_card = app.card(outer, 'Card.TFrame')
        notes_card.pack(fill='both', expand=True)
        notes = app.textbox(notes_card, height=8, readonly=True)
        notes.configure(width=56)
        notes.insert(
            '1.0',
            MIGRATION_NOTES if migration else release.notes,
        )
        notes.configure(state='disabled')
        ttk.Label(
            outer,
            text=(
                'Esta versão vem num instalador novo. Clique em "Abrir página de download", baixe o '
                'arquivo do seu computador e abra. Seus ajustes, chaves e histórico continuam guardados.'
                if self.manual
                else 'Seus ajustes, chaves e histórico continuam exatamente como estão.'
            ),
            style='Small.TLabel',
            wraplength=px(470),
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
            text='Abrir página de download'
            if self.manual
            else ('Instalar agora' if migration else 'Atualizar agora'),
            style='Primary.TButton',
            compound='left',
            command=self.open_page if self.manual else self.start,
        )
        self.now_btn.configure(image=app.icon('download', 18, c['accent_ink']))
        self.now_btn.pack(side='right')
        self.later_btn = ttk.Button(buttons, text='Depois', style='Ghost.TButton', command=self.later)
        self.later_btn.pack(side='right', padx=(0, px(8)))
        w.protocol('WM_DELETE_WINDOW', self.later)
        w.bind('<Escape>', lambda e: self.later())
        feedback._show_centered(app, w)
        self.now_btn.focus_set()

    def open_page(self):
        webbrowser.open(self.release.page_url)
        self.close()

    def start(self):
        if not self.app.begin_update(self.release):
            return
        self.now_btn.configure(state='disabled')
        self.later_btn.configure(text='Cancelar', command=self.cancel)
        self.progress_box.pack(fill='x', pady=(self.app.px(16), 0))

    def set_progress(self, fraction, text):
        if self.window.winfo_exists():
            self.progress['value'] = fraction
            self.progress_text.set(text)

    def cancel(self):
        cancel = getattr(self.app, 'update_cancel', None)
        if cancel is not None:
            cancel.set()
        self.later_btn.configure(state='disabled')
        self.progress_text.set('Cancelando…')

    def later(self):
        if self.now_btn.instate(['disabled']):
            self.cancel()
            return
        if self.migration:
            self.app.save_update_state(migration_later=datetime.now().isoformat(timespec='seconds'))
        else:
            self.app.save_update_state(
                snoozed_version=self.release.version,
                snoozed_until=(datetime.now() + SNOOZE).isoformat(timespec='seconds'),
            )
        self.close()

    def close(self):
        if self.window.winfo_exists():
            self.window.destroy()
        self.app.update_dialog = None
