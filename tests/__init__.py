"""Test package setup.

* Thumbnail downloads are disabled so tests never touch the network.
* Fresh test folders have a placeholder name (``TEST_NAME``), like a real installation.
* The computer is treated as being in light mode, so the "Automático" theme is predictable.
* GUI scripts started by ``test_gui.py`` print every thread's stack and stop if they hang.
* Themed questions get a default answer (the "close/cancel" choice) unless a test
  patches ``receitas.ui.feedback.choose`` or ``ask`` itself, so a forgotten
  question can never block a GUI test waiting for a click. Asked titles are
  recorded in ``QUESTIONS`` for assertions.
"""

import faulthandler
import os

os.environ.setdefault('ESQUEMATIZADOR_OFFLINE', '1')

# test_gui.py sets this for every GUI script: a script still running after that many seconds
# prints where each thread is and stops, so a hang on CI says where it happened.
if os.environ.get('ESQ_GUI_WATCHDOG', '').isdigit():
    faulthandler.dump_traceback_later(int(os.environ['ESQ_GUI_WATCHDOG']), exit=True)

# A real installation always has her name (the welcome guide requires it). Fresh test folders get a
# placeholder, so documents can be made; tests of the missing name clear it on purpose.
TEST_NAME = 'Pessoa Exemplo'
SHIPPED_AUTHOR = None  # the default as shipped (must be empty: no name is ever built in)
try:
    from receitas.config.defaults import DEFAULTS as _DEFAULTS

    SHIPPED_AUTHOR = _DEFAULTS['author']
    _DEFAULTS['author'] = TEST_NAME
except ImportError:
    pass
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
