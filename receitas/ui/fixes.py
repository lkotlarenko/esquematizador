"""Fixing a problem right where it happened, from the button in its explanation.

"Reconectar Google Drive agora", "Corrigir código agora" and "Escolher pasta agora" repair the
problem on the spot (no trip through Configurações) and then send again only what had stopped:
the documents that didn't reach Drive, the recipe that couldn't be read, the documents that
couldn't be saved. Signing in to Google runs in the background; Tk's thread never waits on it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog
from typing import Any

from receitas.services.drive import connect_drive
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.access_code import fix_access_code
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, window

Then = Callable[[], object] | None


class FixesMixin(AppBase):
    """The one-click fixes offered in the error explanations, on the recipe and on the summary."""

    token: Any
    drive_connecting: bool = False

    # --- Google Drive -----------------------------------------------------------------------
    def reconnect_drive(self, then: Then = None) -> None:
        """Sign in to Google again (the page opens in the browser), then send what didn't go."""
        if self.drive_connecting:
            self.toast('A página do Google já está aberta no navegador: entre na sua conta por lá.', 'info')
            return
        if self.busy:
            self.toast('Espere terminar o que está em andamento para reconectar.', 'info')
            return
        if self.settings.get('drive_mode') != 'api':
            self.settings_window('drive')  # the Google Drive folder of this computer needs no sign-in
            return
        settings = dict(self.settings)
        self.drive_connecting = True
        self.status.set('Abrindo a página do Google no navegador. Entre na sua conta para reconectar…')
        self.toast('Abri a página do Google no navegador: entre na sua conta e clique em Permitir.', 'info')

        def sign_in() -> None:
            connect_drive(settings, self.token, interactive=True, renew=True).close()

        def done(_value: object, error: BaseException | None) -> None:
            self.drive_connecting = False
            if getattr(self, 'closed', False):
                return
            if error is not None:
                if not isinstance(error, ServiceError):
                    diagnostic(self.home, error, 'reconectar Google Drive')
                    error = ServiceError('drive_not_connected', detail='reconnect failed')
                self.status.set('O Google Drive continua desconectado.')
                feedback.show_error(window(self), error, actions=self.error_actions())
                return
            self.status.set('Google Drive conectado ✓')
            waiting = self.failed_uploads()
            self.toast('Google Drive conectado de novo ✓')
            if then is not None:
                then()
            elif waiting:
                self.reupload(waiting)

        run_in_background(window(self), sign_in, done, poll_ms=250)

    def choose_drive_folder(self, then: Then = None) -> None:
        """Pick the Google Drive folder of this computer again (it moved), then try again."""
        start = self.settings.get('sync_path') or str(Path.home())
        chosen = filedialog.askdirectory(
            parent=window(self).root, initialdir=start if Path(start).is_dir() else str(Path.home())
        )
        if not chosen:
            return
        if self.save_setting(sync_path=chosen, drive_mode='sync'):
            self.toast('Pasta do Google Drive escolhida ✓')
            if then is not None:
                then()

    # --- the documents' folder --------------------------------------------------------------
    def choose_output_folder(self, then: Then = None) -> None:
        """Pick where the documents go (the old folder is missing), then make them there."""
        start = self.settings.get('output') or str(Path.home())
        chosen = filedialog.askdirectory(
            parent=window(self).root, initialdir=start if Path(start).is_dir() else str(Path.home())
        )
        if not chosen:
            return
        if self.save_setting(output=chosen):
            self.toast('Pasta dos documentos escolhida ✓')
            if then is not None:
                then()

    def save_setting(self, **changes: Any) -> bool:
        """Save a few settings now (the rest stays as it is)."""
        settings = dict(self.settings, **changes)
        try:
            self.store.save(settings, self.local_keys)
        except OSError as exc:
            diagnostic(self.home, exc, 'salvar ajuste')
            feedback.show_error(window(self), 'disk')
            return False
        self.settings = settings
        self.update_mode()
        return True

    # --- access codes ------------------------------------------------------------------------
    def fix_code(self, kind: str, then: Then = None) -> None:
        """ "Corrigir código agora": paste, check and save the code, then read the recipes again."""
        fix_access_code(window(self), kind, then)
