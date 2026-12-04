"""Opening the recipes folder when new documents are ready (Configurações → Rotina).

When a batch makes at least one new document, and nothing else follows on its own (the copy to
Google Drive, when that is set to happen automatically), the "wave" is over:

* with the setting on, the folder opens once: Google Drive in the browser when Drive is used
  and the internet answers, else the folder on this computer (the synced Drive folder or the
  day's folder). The same place isn't opened again within a few minutes, so approving recipes in
  a row never fills the screen with tabs or windows;
* the first time, while she has never answered or changed the setting, a small window asks once:
  **Sim, sempre** / **Sim, só desta vez** / **Não, obrigado**.

A batch whose documents all failed opens nothing and asks nothing.
"""

from __future__ import annotations

import time
from functools import partial
from tkinter import ttk
from typing import Any

from receitas.services.drive import drive_reachable, recipes_location
from receitas.storage.recovery import diagnostic
from receitas.system.desktop import open_url
from receitas.ui import feedback
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, Row, window

AGAIN_AFTER = 10 * 60  # seconds before the same place may open again by itself


class ReadyFolderMixin(AppBase):
    """Count the new documents of a wave and open (or offer to open) the folder once it ends."""

    store: Any
    local_keys: dict[str, str]
    wave_created: int
    last_ready_open: tuple[str, float] | None
    ready_prompt: Any

    def note_created(self, row: Row) -> None:
        """A document came out right (called for each finished recipe of a batch)."""
        if self.stage == 'export_worker' and row.get('status') == 'saved' and row.get('file'):
            self.wave_created = getattr(self, 'wave_created', 0) + 1

    def after_wave(self) -> None:
        """At the end of a batch: if nothing follows on its own, open or offer the folder once."""
        if self.busy or not getattr(self, 'wave_created', 0):
            return  # another step of the same wave started (the copy to Google Drive), or nothing new
        self.wave_created = 0
        if self.settings.get('open_folder_when_ready'):
            self.open_ready_folder()
        elif not self.settings.get('open_folder_asked'):
            self.root.after(400, self.ask_open_folder)

    # --- opening -------------------------------------------------------------------------
    def open_ready_folder(self, force: bool = False) -> None:
        """Google Drive in the browser (when used and online), else the folder on this computer.

        Where to go is worked out in the background (the synced Drive folder may be slow to answer,
        and the internet check takes a moment); the window never waits."""
        settings, home, iso = dict(self.settings), self.home, self.iso

        def where() -> tuple[str | None, Any, bool]:
            web, local = recipes_location(settings, home, iso)
            return web, local, bool(web) and drive_reachable()

        def done(found: Any, error: BaseException | None) -> None:
            if error is not None:
                diagnostic(self.home, error, 'abrir pasta quando prontos')
                return
            web, local, online = found
            target = web or str(local)
            now = time.monotonic()
            last = getattr(self, 'last_ready_open', None)
            if not force and last is not None and last[0] == target and now - last[1] < AGAIN_AFTER:
                return  # just opened: no second tab or window for the same wave of documents
            self.last_ready_open = (target, now)
            if web and online and open_url(web):
                self.toast(
                    'Os documentos estão prontos: abri o Google Drive no navegador ♡',
                    action=lambda: self.open_local_folder(local),
                    action_label='Abrir no computador',
                )
                return
            self.open_local_folder(local)  # no Drive, offline, or no browser: the folder on this computer

        run_in_background(window(self), where, done)

    # --- the question, asked once -----------------------------------------------------------
    def ask_open_folder(self) -> None:
        """The first time new documents are ready: ask (in a small window that doesn't block)."""
        if getattr(self, 'closed', False) or self.settings.get('open_folder_asked'):
            return
        existing = getattr(self, 'ready_prompt', None)
        if existing is not None and existing.winfo_exists():
            return
        app = window(self)
        px = self.px
        w, outer, buttons = feedback._dialog(app, 'Abrir a pasta das receitas?')
        self.ready_prompt = w
        ttk.Label(outer, text='Os documentos estão prontos ✓', style='Section.TLabel').pack(anchor='w')
        ttk.Label(
            outer,
            text='Quer que eu abra a pasta das receitas sempre que os documentos ficarem prontos? '
            'Com o Google Drive, ela abre no navegador; sem ele, aqui no computador.',
            wraplength=px(420),
            justify='left',
        ).pack(anchor='w', pady=(px(8), 0))

        def pick(choice: str) -> None:
            if w.winfo_exists():
                w.destroy()
            self.answer_open_folder(choice)

        for label, choice, style in (
            ('Não, obrigado', 'no', 'Ghost.TButton'),
            ('Sim, só desta vez', 'once', 'Ghost.TButton'),
            ('Sim, sempre', 'always', 'Primary.TButton'),
        ):
            ttk.Button(buttons, text=label, style=style, command=partial(pick, choice)).pack(
                side='right', padx=(px(8), 0)
            )
        w.protocol('WM_DELETE_WINDOW', lambda: pick('no'))
        w.bind('<Escape>', lambda e: pick('no'))
        feedback._show_centered(app, w)

    def answer_open_folder(self, choice: str) -> None:
        """Sim, sempre (on, and open now) · Sim, só desta vez (open now) · Não, obrigado."""
        settings = dict(self.settings, open_folder_asked=True)
        if choice == 'always':
            settings['open_folder_when_ready'] = True
        try:
            self.store.save(settings, self.local_keys)
        except OSError as exc:
            diagnostic(self.home, exc, 'abrir pasta quando prontos')
        self.settings = settings  # remembered for this session even if the disk refused
        if choice in ('always', 'once'):
            self.open_ready_folder(force=True)
            if choice == 'always':
                self.toast('Combinado: vou abrir a pasta sempre que os documentos ficarem prontos ✓', 'info')
        else:
            self.toast('Tudo bem. Se mudar de ideia, é só ligar em Configurações → Rotina.', 'info')
