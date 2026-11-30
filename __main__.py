"""Startup wrapper: errors are never silently lost under pythonw."""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path


def main():
    try:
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
            log = None
        if sys.stderr:
            print(details, file=sys.stderr)
        msg = 'Não foi possível abrir o aplicativo. Execute Abrir.bat para verificar a instalação, ou Diagnostico.bat para ver o erro. Confira espaço em disco e permissões da pasta de dados.'
        if log:
            msg += f'\n\nDiagnóstico: {log}'
        if '--check' in sys.argv:
            return 1
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror('Esquematizador de Receitas', msg, parent=root)
            root.destroy()
        except Exception:
            if sys.platform == 'win32':
                import ctypes

                ctypes.windll.user32.MessageBoxW(None, msg, 'Esquematizador de Receitas', 0x10)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
