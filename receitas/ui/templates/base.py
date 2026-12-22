# mypy: disable-error-code="empty-body"
"""What the parts of the template editor share (``layout``, ``state`` and ``actions``).

``TemplateEditor`` is built from three mixins that reach into one window through ``self``. This
class writes that shared surface down so mypy can check each part on its own, the same way
``ui/state.py`` does for the main window: a part inherits ``EditorBase``, which is this class
while type checking and a plain ``object`` when the program runs. Method bodies are declarations.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from receitas.documents.templates import TemplateLibrary
    from receitas.documents.variables import VariableLibrary
    from receitas.ui.app import App
    from receitas.ui.doc_preview import DocPreview
    from receitas.ui.theme.widgets import TextBox

Template = dict[str, Any]


class EditorFields:
    """The attributes and methods of ``TemplateEditor`` that its parts use from one another."""

    # --- the template being edited ------------------------------------------------------
    app: App
    parent: Any
    on_change: Callable[[], object] | None
    library: TemplateLibrary
    variables: VariableLibrary
    sample_values: dict[str, str]
    name: str
    names: list[str]
    data: Template
    snapshot: Template
    history: list[Template]
    future: list[Template]
    selected: int
    loading: bool
    saved: bool
    last_change: float
    _save_job: str | None
    _preview_job: str | None
    tutorial: Any
    wide: bool | None
    chip_columns: int | None
    opening_sample: bool
    last_sample: Any
    wrapping: Any

    # --- widgets ---------------------------------------------------------------------------
    window: tk.Toplevel
    status: tk.StringVar
    preview: DocPreview
    section_text: TextBox
    section_list: Any
    template_var: tk.StringVar
    template_picker: Any
    editor_title: tk.StringVar
    look_title: tk.StringVar
    look_vars: dict[str, tuple[Any, Any, Any]]  # the fields of Aparência, once built (else empty)
    look_options: dict[str, tk.Variable]
    style_widgets: list[Any]
    chips: list[Any]
    wildcard_chips: list[Any]
    case_chips: list[Any]
    standard_chips: int
    named_chips: dict[Any, str]
    chips_frame: Any
    case_frame: Any
    wildcard_hint: tk.StringVar
    hint_box: Any
    shuffle_button: Any
    readonly_note: Any
    editor_heading: Any
    in_use_note: Any
    use_button: Any
    more_menu: Any
    more_button: Any
    word_button: Any
    undo_button: Any
    redo_button: Any
    up_button: Any
    down_button: Any
    remove_button: Any
    add_button: Any
    add_menu: Any
    own_actions: list[int]
    duplicate_button: Any
    tutorial_button: Any
    head_note: Any
    status_label: Any
    body: Any
    left: Any
    tabs: Any
    tabs_card: Any
    templates_card: Any
    sections_card: Any
    sections_hint: Any
    text_page: Any
    look_page: Any
    preview_box: Any
    preview_side: Any
    preview_tab: Any
    save_badge: Any
    save_label: Any
    save_text: tk.StringVar
    rename_part_button: Any
    copy_part_button: Any
    swatches: Any

    # --- shared methods ----------------------------------------------------------------------
    @property
    def readonly(self) -> bool: ...
    @property
    def vars(self) -> dict[str, tuple[Any, Any, Any]]: ...
    @property
    def option_vars(self) -> dict[str, tk.Variable]: ...
    def fill_look(self, states: bool = True) -> None: ...
    def refresh_templates(self) -> None: ...
    def open_template(self, name: str) -> None: ...
    def refresh_sections(self) -> None: ...
    def show_section(self) -> None: ...
    def highlight_text(self) -> None: ...
    def template_clicked(self, _event: object = None) -> None: ...
    def section_clicked(self, _event: object = None) -> None: ...
    def text_changed(self, _event: object = None) -> None: ...
    def style_changed(self) -> None: ...
    def options_changed(self) -> None: ...
    def insert_wildcard(self, wildcard: str) -> None: ...
    def wrap_case(self, mode: str) -> None: ...
    def move(self, step: int, coalesce: bool = False) -> None: ...
    def add(self, kind: str) -> None: ...
    def remove(self) -> None: ...
    def drag_to(self, target: int) -> None: ...
    def notes(self) -> list[str]: ...
    def undo(self, _event: object = None) -> str: ...
    def redo(self, _event: object = None) -> str: ...
    def schedule_preview(self) -> None: ...
    def refresh_preview(self) -> None: ...
    def save(self) -> bool: ...
    def flush(self) -> bool: ...
    def variable_renamed(self, old: str, new: str) -> None: ...
    def grab(self) -> None: ...
    def new_from_starter(self, key: str) -> None: ...
    def export_template(self, path: str | None = None) -> None: ...
    def import_template(self, path: str | None = None) -> None: ...
    def use_template(self) -> None: ...
    def duplicate(self) -> None: ...
    def rename(self) -> None: ...
    def delete(self) -> None: ...
    def open_in_word(self) -> None: ...
    def close(self) -> None: ...
    def start_tutorial(self, first: bool = False) -> Any: ...
    def rename_section(self) -> None: ...
    def duplicate_section(self) -> None: ...
    def variables_changed(self) -> None: ...
    def show_saving(self, state: str) -> None: ...
    def ask_name(
        self, title: str, initial: str, label: str = 'Nome do modelo', allow_empty: bool = False
    ) -> str | None: ...


if TYPE_CHECKING:
    EditorBase = EditorFields
else:
    EditorBase = object
