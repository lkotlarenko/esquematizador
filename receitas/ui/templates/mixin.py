"""App methods: which template documents use, and opening the editor."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from receitas.documents.templates import (
    BUILTIN_NAME,
    TemplateLibrary,
)
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.state import AppBase, window
from receitas.ui.templates.editor import TemplateEditor


class TemplatesMixin(AppBase):
    """App methods: which template documents use, and the editor window."""

    store: Any
    local_keys: dict[str, str]
    template_window: TemplateEditor | None

    @property
    def templates(self) -> TemplateLibrary:
        return TemplateLibrary(self.home)

    def active_template(self) -> dict[str, Any]:
        """The template documents use. If its file is gone or damaged, that's Modelo Padrão,
        and the settings say so too (instead of naming a template that isn't used)."""
        library = self.templates
        name = self.settings.get('active_template', BUILTIN_NAME)
        if not library.exists(name):
            self.settings['active_template'] = BUILTIN_NAME
        return library.resolve(self.settings['active_template'])

    def set_active_template(self, name: str) -> None:
        self.settings['active_template'] = name
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError as exc:
            diagnostic(self.home, exc, 'modelo em uso')
            feedback.show_error(window(self), 'disk')

    def template_editor(
        self,
        parent: Any = None,
        on_change: Callable[[], object] | None = None,
        tutorial: bool = False,
    ) -> TemplateEditor:
        editor = getattr(self, 'template_window', None)
        if editor is not None and editor.window.winfo_exists():
            editor.window.lift()
            if tutorial:
                editor.start_tutorial()
            return editor
        self.template_window = TemplateEditor(window(self), parent, on_change, tutorial=tutorial)
        return self.template_window
