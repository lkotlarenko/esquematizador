# mypy: disable-error-code="empty-body"
"""What the main window's parts share: the ``App`` state every mixin reads and writes.

``App`` (``ui/app.py``) is built from mixins, each owning one area (history, review, summary…).
They all reach into the same window through ``self``. This protocol writes that shared surface
down, so mypy can check a mixin on its own: a typed mixin inherits from ``AppBase``, which is this
class while type checking and a plain ``object`` when the program runs (so nothing here ever
replaces the real methods). The method bodies are only declarations.

Widgets that are only configured or packed are typed ``Any``; the data (rows, settings, the day)
and the shared methods have real types.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from receitas.ui.app import App

Row = dict[str, Any]


class AppState:
    """The attributes and methods of ``App`` that its mixins use from one another."""

    # --- the window and its data -------------------------------------------------
    root: tk.Tk
    home: Path
    settings: dict[str, Any]
    keys: dict[str, str]
    colors: dict[str, str]
    rows: list[Row]
    iso: str
    today_iso: str
    current: str | None
    busy: bool
    closed: bool
    editor_dirty: bool
    loading_editor: bool
    history_unsaved: bool
    events: queue.Queue[Any]
    recovery_notices: list[str]
    worker_notices: list[dict[str, Any]]
    draft_id: str | None
    completed_count: int
    stop: threading.Event  # set by Pausar
    stage: str  # the worker running ("process_worker", "export_worker"…) or ''
    batch_ids: list[str]
    summary: dict[str, Any] | None  # what the summary card shows, None when hidden
    auto_after_process: bool
    auto_after_export: bool
    compact_layout: bool
    onboarding: Any
    last_pdf: Path | None
    preview_page: Any
    _theme_generation: int  # bumped whenever the theme or text size changes

    # --- widgets (configured, packed and read by several parts) -------------------
    recipes: Any
    input: tk.Text
    ingredients: tk.Text
    textbox: Any
    source: Any
    source_title: Any
    name: Any
    channel: Any
    status: Any
    progress: Any
    summary_saved: Any
    summary_title: Any
    summary_text: Any
    summary_icon: Any
    summary_export_btn: Any
    summary_retry_btn: Any
    summary_resend_btn: Any
    summary_review_btn: Any
    reviewbtn: Any
    videobtn: Any
    exportbtn: Any
    stopbtn: Any
    runbtn: Any
    activity: Any
    progress_title: Any
    lockables: list[Any]
    toaster: Any
    notebox: Any
    calendar_window: Any

    # --- theme helpers ---------------------------------------------------------------
    def px(self, value: float) -> int: ...
    def space(self, size: str) -> int: ...
    def icon(
        self,
        name: str,
        size: int = 18,
        color: str | None = None,
        key: Any = None,
        background: str | None = None,
    ) -> Any: ...
    def card(self, parent: Any, style: str = 'Card.TFrame', padding: Any = None) -> Any: ...
    def button_icon(self, name: str, size: int = 18, color: str | None = None) -> Any: ...

    # --- talking to her -----------------------------------------------------------------
    def toast(
        self,
        text: str,
        kind: str = 'success',
        action: Callable[[], object] | None = None,
        action_label: str = 'Desfazer',
        duration: int | None = None,
    ) -> None: ...
    def inform(self, title: str, message: str, icon: str = 'help') -> None: ...
    def error_actions(self, row: Row | None = None) -> dict[str, Callable[[], object]]: ...
    def open_link(self, url: str) -> None: ...

    def settings_window(self, tab: str | None = None) -> None: ...
    def open_recipes_folder(self) -> None: ...
    def open_local_folder(self, path: Any) -> None: ...

    # --- the list, the review panel and the controls ----------------------------------
    def get(self, vid: str | None = None) -> Row | None: ...
    def refresh(self, ids: Iterable[str] | None = None) -> None: ...
    def exportable(self) -> list[Row]: ...
    def update_controls(self) -> None: ...
    def update_view(self) -> None: ...
    def update_notebox(self, r: Row | None) -> None: ...
    def update_placeholder(self) -> None: ...
    def dismiss_summary(self) -> None: ...
    def check_edits(self) -> bool: ...
    def load_editor(self, vid: str | None) -> None: ...
    def persist(self) -> None: ...
    def change_day(self, target: str) -> None: ...
    def save_draft(self) -> bool: ...
    def load_day(self) -> None: ...
    def statefile(self) -> Path: ...
    def ensure_history_saved(self) -> bool: ...
    def save_review(self) -> bool: ...
    def add(self) -> bool: ...
    def close(self) -> None: ...
    def style(self) -> None: ...

    # --- work ----------------------------------------------------------------------------
    def start(self, items: list[Row], worker: Callable[..., object]) -> None: ...
    def emit(self, r: Row) -> None: ...
    def note_created(self, row: Row) -> None: ...
    def after_wave(self) -> None: ...
    def notice(self, kind: str = '', message: str = '') -> None: ...
    def kick_animation(self) -> None: ...
    def finish_batch(self) -> None: ...
    def export(self) -> None: ...
    def upload(self) -> None: ...
    def on_update_event(self, kind: str, payload: Any) -> bool: ...
    def consent_pending(self) -> bool: ...
    def process_worker(self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str) -> None: ...
    def upload_worker(self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str) -> None: ...
    def export_one(self, vid: str | None = None) -> None: ...
    def reupload(self, rows: list[Row] | None = None) -> None: ...
    def failed_uploads(self) -> list[Row]: ...
    def offer_transcription(self, rows: list[Row]) -> None: ...
    def update_document(self) -> None: ...
    def template_editor(
        self, parent: Any = None, on_change: Callable[[], object] | None = None, tutorial: bool = False
    ) -> Any: ...
    def active_template(self) -> dict[str, Any]: ...
    def undo_approvals(self, before: dict[str, Row]) -> None: ...


if TYPE_CHECKING:
    AppBase = AppState
else:
    AppBase = object


def window(part: object) -> App:
    """The whole window, for helpers that take it (``feedback``, ``modal``…); every mixin is part of it."""
    return cast('App', part)
