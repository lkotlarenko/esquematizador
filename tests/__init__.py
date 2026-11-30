"""Test package setup.

* Thumbnail downloads are disabled so tests never touch the network.
* The computer is treated as being in light mode, so the "Automático" theme is predictable.
* Themed questions get a default answer (the "close/cancel" choice) unless a test
  patches ``receitas.ui.feedback.choose`` or ``ask`` itself, so a forgotten
  question can never block a GUI test waiting for a click. Asked titles are
  recorded in ``QUESTIONS`` for assertions.
"""

import os

os.environ.setdefault('ESQUEMATIZADOR_OFFLINE', '1')
QUESTIONS = []

try:
    from receitas.ui import feedback as _feedback
    from receitas.ui import system_theme as _system_theme
except ImportError:  # Tk or Pillow not installed: unit tests still run
    _feedback = _system_theme = None

if _system_theme is not None:
    # "Automático" follows the computer; tests must not depend on the developer's desktop.
    _system_theme.system_prefers_dark = lambda platform=None: False

if _feedback is not None:

    def _auto_choose(app, title, message, options, icon='help', default=0, escape=None):
        QUESTIONS.append(title)
        return escape

    _feedback.choose = _auto_choose

    def _auto_compare(app, title, message, left, right, options, changed=(), escape=None):
        QUESTIONS.append(title)
        return escape

    _feedback.compare = _auto_compare
