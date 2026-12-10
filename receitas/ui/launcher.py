"""Start the desktop window with a single-instance lock and friendly error screens."""

import sys
import tkinter as tk
from tkinter import messagebox
from types import TracebackType

from receitas.errors import OPEN_DATA, RETRY, AppError
from receitas.storage.recovery import AlreadyRunning, InstanceLock, diagnostic
from receitas.system.desktop import enable_dpi_awareness
from receitas.ui import feedback, present
from receitas.ui.app import APP_HOME, App
from receitas.update import installer


def main() -> None:
    """Start the app once (a second copy only says it is already open)."""
    enable_dpi_awareness()  # before the first window: sharp text at 125 %/150 % on Windows
    try:
        with InstanceLock(APP_HOME / 'app.lock'):
            run_desktop()
        # macOS/Linux update: the new version starts now that this copy has let go of its lock.
        installer.relaunch_after_exit()
    except AlreadyRunning:
        root = tk.Tk()
        root.withdraw()
        try:
            messagebox.showinfo(
                'Esquematizador de Receitas',
                'O programa já está aberto. Procure a janela dele na barra de tarefas, lá embaixo.',
                parent=root,
            )
        finally:
            root.destroy()


def ready_symbols(app: App, quiet_s: float = 1.5) -> None:
    """Have ✓ and the emojis ready before the first one is shown (see ``system/fonts``)."""
    from tkinter import font as tkfont

    from receitas.system import fonts
    from receitas.ui.background import run_in_background

    waiting = list(fonts.SYMBOLS)

    def search() -> None:
        if getattr(app, 'closed', False) or not waiting:
            return
        if not app.busy and fonts.idle_seconds() >= quiet_s:  # never while she is typing or clicking
            app.bodyfont.measure(waiting.pop(0))
        app.root.after(700, search)

    families = [f for f in tkfont.families(app.root) if not f.startswith('@')]
    run_in_background(app, lambda: fonts.open_all(families), lambda *_: search(), poll_ms=250)


def run_desktop() -> None:
    """Open the main window, schedule the start-up checks and run Tk until the window closes."""
    if sys.platform == 'win32':
        try:
            import ctypes

            from receitas.system.desktop import APP_ID

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    try:
        first = not any(
            (APP_HOME / name).exists()
            for name in ('config.json', 'settings.json', 'days', 'drafts', 'keys.env', 'onboarding.json')
        )
        present.prepare(None, root)  # out of sight until it is complete (and maximised, if she left it so)
        app = App(root)
        present.present(app, root)
        app.offer_onboarding(first)
        if not first and (
            not app.settings['author'].strip() or (app.migrated and not app.settings['social_handle'].strip())
        ):
            # Her name signs every recipe, so it is asked again whenever it is missing; after an update
            # from an older version, the details that are no longer built in are asked once too.
            root.after(300, lambda: app.onboarding(start=1))
        root.after(4000, installer.clean_previous_version)  # the new version opened fine
        root.after(6000, app.listening_startup)
        app.watch_clipboard()
        app.schedule_backup()
        try:
            app.active_template()  # the template in use adds its variables to Minhas variáveis if missing
        except Exception as exc:  # only a comfort: the template still works with the words it carries
            diagnostic(app.home, exc, 'variáveis do modelo')
        root.after(1500, lambda: app.offer_quota_retry() or app.remind_waiting())
        if sys.platform == 'win32':
            root.after(1000, lambda: ready_symbols(app))
        if not app.report_failed_update():
            app.schedule_update_check()
    except Exception:
        root.destroy()
        raise

    def callback_error(_exc_type: type[BaseException], exc: BaseException, _tb: TracebackType | None) -> None:
        diagnostic(APP_HOME, exc, 'interface')
        try:
            feedback.show_error(
                app,
                exc if isinstance(exc, AppError) else AppError('unexpected', detail=type(exc).__name__),
                actions={RETRY: lambda: None, OPEN_DATA: app.open_data_folder},
            )
        except Exception:
            messagebox.showerror('Algo deu errado', 'Aconteceu um problema inesperado. Tente de novo.')

    root.report_callback_exception = callback_error
    root.mainloop()
