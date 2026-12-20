"""Tentar enviar novamente: sending to Google Drive again the documents whose upload failed.

Only the Word files that didn't reach Drive are sent again: nothing is searched again, nothing is
read again by the AI, and no new file is made on this computer. Offered on the recipe's note
("Tentar enviar novamente"), on the summary card after a batch ("Tentar enviar novamente (N)"),
in the ⋯ menu, and as "Tentar novamente" in the explanation of a failed upload.

When Google refused the connection itself (the permission expired), the same buttons say
"Reconectar Google Drive agora": she signs in again on Google's page and the documents go
right after (``ui/fixes.py``), without a trip through Configurações.
"""

from __future__ import annotations

from pathlib import Path
from tkinter import ttk
from typing import Any

from receitas.ui.state import AppBase, Row


class DriveRetryMixin(AppBase):
    """Send the failed documents to Google Drive again."""

    resendbtn: Any

    def failed_uploads(self) -> list[Row]:
        """Recipes whose document exists on this computer but didn't reach Google Drive."""
        return [
            r
            for r in self.rows
            if r.get('status') == 'upload_error' and r.get('file') and not r.get('document_dirty')
        ]

    def reupload(self, rows: list[Row] | None = None) -> None:
        """Send only these documents (or every failed one) to Google Drive again."""
        if self.busy:
            self.toast('Espere terminar o que está em andamento para enviar de novo.', 'info')
            return
        chosen = [r for r in (rows if rows is not None else self.failed_uploads()) if r.get('file')]
        missing = [r for r in chosen if not Path(r['file']).is_file()]
        chosen = [r for r in chosen if r not in missing]
        if missing and not chosen:
            self.toast(
                'Não encontrei o documento neste computador: ele pode ter sido movido ou apagado.',
                'info',
            )
            return
        if not chosen:
            self.toast('Não há documentos esperando para ir ao Google Drive.', 'info')
            return
        if self.settings.get('drive_mode', 'off') == 'off':
            self.settings_window('drive')
            return
        self.dismiss_summary()
        self.start(chosen, self.upload_worker)

    @staticmethod
    def disconnected(rows: list[Row]) -> bool:
        """Google refused the connection itself: signing in again comes before sending again."""
        return any(r.get('error_kind') == 'drive_not_connected' for r in rows)

    def resend_all(self) -> None:
        """The summary card's button: reconnect first when that was the problem, then send."""
        waiting = self.failed_uploads()
        if self.disconnected(waiting):
            self.reconnect_drive(then=lambda: self.reupload(self.failed_uploads()))
        else:
            self.reupload(waiting)

    def resend_current(self) -> None:
        """The button on the recipe's note."""
        r = self.get()
        if r is not None and self.disconnected([r]):
            vid = r['id']
            self.reconnect_drive(then=lambda: self.reupload([x] if (x := self.get(vid)) else []))
        else:
            self.reupload([r] if r else [])

    # --- the button on the recipe's note ---------------------------------------------------
    def build_resend_button(self, parent: Any) -> None:
        """The button on the recipe's note (shown only when its upload failed)."""
        self.resendbtn = ttk.Button(
            parent, text='Tentar enviar novamente', style='Attention.TButton', command=self.resend_current
        )

    def update_resend(self, row: Row | None) -> None:
        """Show "Tentar enviar novamente" on the note of a recipe whose upload failed."""
        button = getattr(self, 'resendbtn', None)
        if button is None:
            return
        wanted = bool(row) and row in self.failed_uploads() and not self.busy
        if wanted and row is not None:
            text = 'Reconectar Google Drive agora' if self.disconnected([row]) else 'Tentar enviar novamente'
            if button.cget('text') != text:
                button.configure(text=text)
        if wanted and not button.winfo_manager():
            # Before the note: the packer gives the button its room first, so it is never cut.
            button.pack(side='right', anchor='n', padx=(self.px(8), 0), before=self.note_label)
        elif not wanted and button.winfo_manager():
            button.pack_forget()
