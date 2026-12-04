"""The event pump: worker events become card updates, gathered so the window stays smooth."""

from __future__ import annotations

import queue
import time

from receitas.domain.eta import estimate
from receitas.domain.review import eligible_for_export
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.state import AppBase, window
from receitas.ui.workers.batch import STAGE_TITLES


class EventsMixin(AppBase):
    """Reading worker events on the Tk thread."""

    active_ids: set[str]
    steps: dict[str, str]
    progress_failed: bool
    stage_total: int
    pending_cards: set[str]
    pending_activity: str | None
    close_when_idle: bool
    last_card_refresh: float
    poll_id: str

    # --- the event pump -------------------------------------------------------------------
    # Card updates are gathered and drawn at most this often while work is running.
    CARD_REFRESH = 0.15

    def poll(self) -> None:
        dirty: set[str] = getattr(self, 'pending_cards', set())
        urgent = False
        try:
            for _ in range(500):
                kind, val = self.events.get_nowait()
                if kind == 'row':
                    self.active_ids.discard(val['id'])
                    self.note_created(val)  # for "abrir a pasta quando ficarem prontos"
                    old = self.get(val['id'])
                    if old is not None:
                        old.update(val)
                    self.batch_ids = getattr(self, 'batch_ids', []) + [val['id']]
                    self.completed_count += 1
                    dirty.add(val['id'])
                    urgent = True
                    if self.settings.get('reduce_motion'):
                        self.progress['value'] = self.completed_count
                    title, template = STAGE_TITLES.get(self.stage, ('', ''))
                    left = estimate(
                        time.monotonic() - getattr(self, 'batch_started', time.monotonic()),
                        self.completed_count,
                        getattr(self, 'stage_total', 0),
                    )
                    if title:
                        self.progress_title.set(f'{title} · {left}' if left else title)
                    if template:
                        self.pending_activity = template.format(
                            done=min(self.completed_count + 1, self.stage_total), total=self.stage_total
                        )
                    if self.current == val['id']:
                        self.load_editor(self.current)
                elif kind == 'active':
                    self.active_ids.add(val)
                    dirty.add(val)
                elif kind == 'thumb':
                    dirty.add(val)
                elif kind.startswith('update_'):
                    self.on_update_event(kind, val)
                elif kind == 'working':
                    self.pending_activity = str(val)
                elif kind == 'step':
                    vid, text = val
                    if self.steps.get(vid) != text:
                        self.steps[vid] = text
                        self.pending_activity = text
                        dirty.add(vid)
                elif kind in ('notice', 'history_failed'):
                    self.progress_failed = True
                    if kind == 'history_failed':
                        self.history_unsaved = True
                    if val not in self.worker_notices:
                        self.worker_notices.append(val)
                elif kind == 'done':
                    dirty.clear()
                    self.pending_activity = None
                    closing = getattr(self, 'close_when_idle', False)
                    self.close_when_idle = False
                    self.active_ids.clear()
                    self.busy = False
                    self.progress['value'] = self.completed_count
                    self.stopbtn.configure(state='normal')
                    self.ingredients.configure(state='normal')
                    self.input.configure(state='normal')
                    for w in self.lockables:
                        w.configure(state='normal')
                    self.load_editor(self.current)
                    self.refresh()
                    if not closing:
                        self.finish_batch()
                    self.batch_ids = []
                    self.update_controls()
                    self.update_view()
                    if closing:
                        # The user asked to close while work was running.
                        self.auto_after_process = self.auto_after_export = False
                        self.root.after_idle(self.close)
                    elif self.auto_after_process:
                        self.auto_after_process = False
                        if (
                            not self.stop.is_set()
                            and not self.progress_failed
                            and any(eligible_for_export(r, True) for r in self.rows)
                        ):
                            self.export()
                    elif self.auto_after_export:
                        self.auto_after_export = False
                        if (
                            not self.stop.is_set()
                            and not self.progress_failed
                            and any(
                                r['file'] and not r['uploaded'] and not r.get('document_dirty')
                                for r in self.rows
                            )
                        ):
                            self.upload()
                    if not closing:
                        self.after_wave()  # open (or offer) the recipes folder once the wave ends
        except queue.Empty:
            pass
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico')
            feedback.show_error(window(self), 'disk', actions=self.error_actions())
        finally:
            if not getattr(self, 'closed', False):
                self.flush_cards(dirty, urgent)
                self.poll_id = self.root.after(80, self.poll)

    def flush_cards(self, dirty: set[str], urgent: bool = False) -> None:
        """Draw the gathered changes: right away for a finished recipe, otherwise a few times a second."""
        self.pending_cards = dirty
        now = time.monotonic()
        if not (dirty or getattr(self, 'pending_activity', None)):
            return
        if not urgent and now - getattr(self, 'last_card_refresh', 0.0) < self.CARD_REFRESH:
            return
        self.last_card_refresh = now
        if getattr(self, 'pending_activity', None):
            if self.busy:
                self.activity.set(self.pending_activity)
            self.pending_activity = None
        if dirty:
            self.pending_cards = set()
            self.refresh(dirty)
