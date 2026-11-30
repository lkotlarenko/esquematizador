"""Start the desktop window with a single-instance lock and friendly error dialogs."""

import sys
import tkinter as tk
from tkinter import messagebox

from receitas.storage.recovery import AlreadyRunning, InstanceLock, diagnostic
from receitas.ui.app import APP_HOME, App


def main():
    try:
        with InstanceLock(APP_HOME / 'app.lock'):
            run_desktop()
    except AlreadyRunning:
        root = tk.Tk()
        root.withdraw()
        try:
            messagebox.showinfo(
                'Esquematizador de Receitas',
                'O aplicativo já está aberto. Use a janela existente para evitar conflitos no histórico.',
                parent=root,
            )
        finally:
            root.destroy()


def run_desktop():
    if sys.platform == 'win32':
        try:
            import ctypes

            from receitas.system.shortcut import APP_ID

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    try:
        first = not any(
            (APP_HOME / name).exists()
            for name in ('config.json', 'settings.json', 'days', 'drafts', 'keys.env', 'onboarding.json')
        )
        app = App(root)
        app.offer_onboarding(first)
        if not first:
            # After an update from an older version, ask once for the details that are no longer built in.
            if app.migrated and not (
                app.settings['author'].strip() and app.settings['social_handle'].strip()
            ):
                root.after(300, lambda: app.onboarding(start=1))
            else:
                root.after_idle(app.offer_startup_clear)
    except Exception:
        root.destroy()
        raise

    def callback_error(exc_type, exc, tb):
        diagnostic(APP_HOME, exc, 'interface')
        messagebox.showerror(
            'Erro inesperado',
            'Não foi possível concluir a ação. Tente novamente. Se persistir, abra Mais opções → Abrir pasta de dados e logs e envie o arquivo runtime.log para quem cuida do aplicativo.',
        )

    root.report_callback_exception = callback_error
    root.mainloop()
