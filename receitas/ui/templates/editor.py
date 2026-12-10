"""The template editor: one window with the template picker, its parts, the text and look of
the chosen part, and a live preview."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from receitas.documents.templates import (
    BUILTIN_NAME,
    TemplateLibrary,
)
from receitas.documents.variables import VariableLibrary
from receitas.ui import present
from receitas.ui.doc_preview import SAMPLES, prune_samples
from receitas.ui.templates.actions import EditorActions
from receitas.ui.templates.layout import EditorLayout
from receitas.ui.templates.state import EditorState

if TYPE_CHECKING:
    from receitas.ui.app import App

LOOK_MS = 700  # the Aparência tab is built out of sight this long after the window appears


class TemplateEditor(EditorLayout, EditorState, EditorActions):
    """One editor window (see layout/state/actions)."""

    def __init__(
        self,
        app: App,
        parent: Any = None,
        on_change: Callable[[], object] | None = None,
        tutorial: bool = False,
    ) -> None:
        self.app = app
        self.parent = parent or app.root
        self.on_change = on_change
        self.library = TemplateLibrary(app.home)
        self.name = ''  # until open_template below
        self.data = {}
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
        present.present(app, self.window)  # appears complete, in one frame
        app.root.after(LOOK_MS, self.ensure_look)  # ready before she asks for it
        self.tutorial = None
        if not app.settings.get('template_tutorial_seen', False) and not tutorial:
            self.window.after(450, lambda: self.window.winfo_exists() and self.start_tutorial(first=True))
        elif tutorial:
            self.window.after(250, lambda: self.window.winfo_exists() and self.start_tutorial())
