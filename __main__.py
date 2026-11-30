"""Startup wrapper: errors are never silently lost under pythonw.

Modes:
  (no arguments)     open the app
  --check            import everything and exit (used by the installer and updater)
  --shortcut         create the Windows desktop shortcut
  --apply-update S A P   swap in the prepared version S into folder A after process P exits
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

FRIENDLY_STARTUP_ERROR = (
    'O Esquematizador não conseguiu abrir.\n\n'
    'Isso costuma acontecer quando a instalação ficou incompleta.\n\n'
    'O que tentar agora:\n'
    '1. Feche esta mensagem e dê dois cliques em Abrir.bat, dentro da pasta do programa.\n'
    '2. Se continuar, abra Diagnostico.bat e mande uma foto da tela para quem cuida do programa.'
)


def main():
    try:
        if '--apply-update' in sys.argv:
            from receitas.update.apply import apply_update

            i = sys.argv.index('--apply-update')
            staging, app_dir, pid = sys.argv[i + 1 : i + 4]
            return 0 if apply_update(staging, app_dir, int(pid)) else 1
        if '--shortcut' in sys.argv:
            from receitas.config.validation import SetupError
            from receitas.system.shortcut import create_desktop_shortcut

            try:
                create_desktop_shortcut()
            except SetupError as exc:
                print(str(exc))
                return 1
            return 0
        from receitas.ui.launcher import main as run

        if '--check' in sys.argv:
            from receitas import __version__

            print(f'Esquematizador {__version__}: importacao OK')
            return 0
        run()
        return 0
    except Exception as exc:
        # Keep this dependency-free: the error may be a missing library.
        home = Path(
            os.environ.get('ESQUEMATIZADOR_HOME')
            or Path(os.environ.get('APPDATA') or Path.home() / '.config') / 'EsquematizadorReceitas'
        )
        log = home / 'startup.log'
        details = (
            type(exc).__name__
            + '\n'
            + ''.join(
                f'{Path(frame.filename).name}:{frame.lineno} {frame.name}\n'
                for frame in traceback.extract_tb(exc.__traceback__)
            )
        )
        try:
            home.mkdir(parents=True, exist_ok=True)
            with log.open('a', encoding='utf-8') as f:
                f.write(f'\n{datetime.now().isoformat()}\n{details}\n')
        except OSError:
            pass
        if sys.stderr:
            print(details, file=sys.stderr)
        if '--check' in sys.argv or '--apply-update' in sys.argv:
            return 1
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror('Esquematizador de Receitas', FRIENDLY_STARTUP_ERROR, parent=root)
            root.destroy()
        except Exception:
            if sys.platform == 'win32':
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    None, FRIENDLY_STARTUP_ERROR, 'Esquematizador de Receitas', 0x10
                )
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
