"""Open files and folders with the operating system default application."""

import os
import subprocess
import sys

# Windows taskbar identity; the installer gives its shortcuts the same ID.
APP_ID = 'EsquematizadorReceitas.Desktop'


def open_path(path):
    if sys.platform == 'win32':
        os.startfile(str(path))
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', str(path)])
    else:
        subprocess.Popen(['xdg-open', str(path)])
