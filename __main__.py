"""Startup wrapper: errors are never silently lost under pythonw.

Modes:
  (no arguments)     open the app
  --check            import everything and exit (used by the installer build smoke test)
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

FRIENDLY_STARTUP_ERROR = (
    'O Esquematizador não conseguiu abrir.\n\n'
    'Isso costuma acontecer quando a instalação ficou incompleta ou um arquivo foi apagado.\n\n'
    'O que tentar agora:\n'
    '1. Feche esta mensagem e abra o programa de novo.\n'
    '2. Se continuar, instale de novo a versão mais recente. Seus ajustes e receitas continuam guardados.\n'
    '3. Se ainda assim não abrir, mande uma foto desta mensagem para quem cuida do programa.'
)


def main():
    try:
        from receitas.ui.launcher import main as run

        if '--check' in sys.argv:
            from receitas import __version__
            from receitas.system.desktop import icon_file

            if sys.platform == 'win32' and icon_file() is None:
                # The titlebar and taskbar icon must ship with the app (multi-size .ico).
                raise FileNotFoundError('Receitas.ico')
            if sys.platform == 'win32':
                import comtypes.client  # noqa: F401  # Word for PDFs and printing must ship too
                import docx  # noqa: F401  # loaded later, when a document is made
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
        if '--check' in sys.argv:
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
