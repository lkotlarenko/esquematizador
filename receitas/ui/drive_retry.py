"""Tentar enviar novamente: sending to Google Drive again the documents whose upload failed.

Only the Word files that didn't reach Drive are sent again: nothing is searched again, nothing is
read again by the AI, and no new file is made on this computer. Offered on the recipe's note
("Tentar enviar novamente"), on the summary card after a batch ("Tentar enviar novamente (N)"),
in the ⋯ menu, and as "Tentar novamente" in the explanation of a failed upload.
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

    # --- the button on the recipe's note ---------------------------------------------------
    def build_resend_button(self, parent: Any) -> None:
        """The button on the recipe's note (shown only when its upload failed)."""
        self.resendbtn = ttk.Button(
            parent,
            text='Tentar enviar novamente',
            style='Attention.TButton',
            command=lambda: self.reupload([r] if (r := self.get()) else []),
        )

    def update_resend(self, row: Row | None) -> None:
        """Show "Tentar enviar novamente" on the note of a recipe whose upload failed."""
        button = getattr(self, 'resendbtn', None)
        if button is None:
            return
        wanted = bool(row) and row in self.failed_uploads() and not self.busy
        if wanted and not button.winfo_manager():
            button.pack(side='right', anchor='n', padx=(self.px(8), 0))
        elif not wanted and button.winfo_manager():
            button.pack_forget()
