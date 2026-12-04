"""The template editor: one window with the template picker, its parts, the text and look of
the chosen part, and a live preview."""

from pathlib import Path

from receitas.documents.templates import (
    BUILTIN_NAME,
    TemplateLibrary,
)
from receitas.documents.variables import VariableLibrary
from receitas.ui.doc_preview import SAMPLES, prune_samples
from receitas.ui.templates.actions import EditorActions
from receitas.ui.templates.layout import EditorLayout
from receitas.ui.templates.state import EditorState


class TemplateEditor(EditorLayout, EditorState, EditorActions):
    """One editor window (see layout/state/actions)."""

    def __init__(self, app, parent=None, on_change=None, tutorial=False):
        self.app = app
        self.parent = parent or app.root
        self.on_change = on_change
        self.library = TemplateLibrary(app.home)
        self.name = None
        self.data = None
        self.selected = 0
        self.loading = False
        self.saved = True
        self._save_job = None
        self._preview_job = None
        self.variables = VariableLibrary(app.home)
        self.sample_values = self.variables.sample()  # one example per variable, for the preview
        prune_samples(Path(app.home) / SAMPLES)
        self.build()
        names = self.library.names()
        active = app.settings.get('active_template', BUILTIN_NAME)
        self.open_template(active if active in names else BUILTIN_NAME)
        self.tutorial = None
        if not app.settings.get('template_tutorial_seen', False) and not tutorial:
            self.window.after(450, lambda: self.window.winfo_exists() and self.start_tutorial(first=True))
        elif tutorial:
            self.window.after(250, lambda: self.window.winfo_exists() and self.start_tutorial())
