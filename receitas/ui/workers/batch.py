"""Running a batch in the background: start, save each finished recipe, pause, notices.

Workers never touch Tk: they put events on ``self.events``; ``events.py`` reads them."""

from __future__ import annotations

import copy
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from receitas.services.http import ServiceError
from receitas.storage import index
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.ui.state import AppBase, Row

STAGE_TITLES = {
    'process_worker': ('Buscando receitas', 'Buscando {done} de {total} receitas…'),
    'export_worker': ('Criando documentos', 'Criando {done} de {total} documentos…'),
    'upload_worker': ('Enviando ao Google Drive', 'Enviando para o Google Drive ({done} de {total})…'),
    'update_worker': ('Atualizando o documento', 'Atualizando o documento…'),
}


class BatchMixin(AppBase):
    """Shared machinery of every background job."""

    active_ids: set[str]
    steps: dict[str, Any]
    progress_failed: bool
    stage_total: int
    batch_started: float
    checkpoint_rows: list[Row]
    checkpoint_index: dict[str, Row]
    checkpoint_path: Path

    # --- running a batch in the background ----------------------------------------
    def start(self, items: list[Row], worker: Callable[..., object]) -> None:
        if self.busy or not items or not self.check_edits() or not self.ensure_history_saved():
            self.auto_after_process = False
            self.auto_after_export = False
            return
        self.active_ids = set()
        self.steps = {}
        self.worker_notices = []
        self.batch_ids = []
        self.busy = True
        self.kick_animation()
        self.summary = None
        self.progress_failed = False
        self.stage = getattr(worker, '__name__', '')
        self.stage_total = len(items)
        self.stop.clear()
        self.completed_count = 0
        self.batch_started = time.monotonic()  # for "faltam uns 2 minutos"
        self.progress.configure(maximum=len(items), value=0)
        title, _ = STAGE_TITLES.get(self.stage, ('Trabalhando', ''))
        self.progress_title.set(title)
        self.activity.set('Começando…')
        self.input.configure(state='disabled')
        self.ingredients.configure(state='disabled')
        for w in self.lockables:
            w.configure(state='disabled')
        self.exportbtn.pack_forget()
        self.stopbtn.configure(state='normal')
        self.status.set('')
        self.toaster.dismiss_all()
        self.update_view()
        snapshots = copy.deepcopy(items)
        settings = copy.deepcopy(self.settings)
        settings['template_data'] = self.active_template()
        keys = dict(self.keys)
        iso = self.iso
        self.checkpoint_rows = copy.deepcopy(self.rows)
        self.checkpoint_index = {r['id']: r for r in self.checkpoint_rows}
        self.checkpoint_path = self.statefile()

        def run() -> None:
            try:
                worker(snapshots, settings, keys, iso)
            except Exception as e:
                diagnostic(self.home, e, 'processamento')
                self.notice(e.kind if isinstance(e, ServiceError) else 'unexpected')
            finally:
                self.events.put(('done', None))

        threading.Thread(target=run, daemon=True).start()

    def emit(self, r: Row) -> None:
        # Only the background coordinator calls this; fsync never blocks Tk's event loop.
        self.checkpoint_index[r['id']].update(r)
        try:
            atomic_json(self.checkpoint_path, self.checkpoint_rows)
            index.refresh(self.home, self.checkpoint_path.stem, self.checkpoint_rows)
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico')
            self.stop.set()
            self.events.put(('history_failed', {'kind': 'disk', 'message': ''}))
        self.events.put(('row', r))

    def pause(self) -> None:
        self.stop.set()
        self.stopbtn.configure(state='disabled')
        self.activity.set('Pausando… as receitas que já começaram terminam em instantes.')

    def notice(self, kind: str = '', message: str = '') -> None:
        """Called from worker threads: remember a problem to explain when the batch ends."""
        self.events.put(('notice', {'kind': kind, 'message': message}))
