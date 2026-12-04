"""Sending documents to Google Drive (the synced folder, or the advanced direct upload)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from receitas.errors import technical_details
from receitas.services.drive import connect_drive, sync_local, upload_drive
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.state import AppBase, Row, window


class UploadsMixin(AppBase):
    """Google Drive."""

    token: Any

    def upload(self) -> None:
        if self.settings['drive_mode'] == 'off':
            if feedback.ask(
                window(self),
                'Google Drive desligado',
                'O envio ao Google Drive está desligado. Quer ligar agora em Configurações?',
                confirm='Abrir Configurações',
            ):
                self.settings_window('drive')
            return
        rows = [r for r in self.rows if r['file'] and not r['uploaded'] and not r.get('document_dirty')]
        if not rows:
            self.toast('Não há documentos novos para enviar ao Google Drive.', 'info')
            return
        self.start(rows, self.upload_worker)

    # --- Google Drive -----------------------------------------------------------------
    def upload_worker(self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str) -> None:
        # Reuse one authenticated Drive client for the entire batch.
        drive = None
        if s['drive_mode'] == 'api':
            try:
                drive = connect_drive(s, self.token)
            except ServiceError as exc:
                for r in rows:
                    if self.stop.is_set():
                        break
                    r.update(
                        status='upload_error',
                        error_kind=exc.kind,
                        error_detail=technical_details(exc),
                        note=(r.get('note', '') + ' | ' if r.get('export_warning') else '') + str(exc),
                    )
                    self.emit(r)
                self.notice(exc.kind)
                return
        try:
            self.upload_rows(rows, s, k, iso, drive)
        finally:
            if drive is not None:
                try:
                    drive.close()
                except Exception as exc:
                    diagnostic(self.home, exc, 'encerrar Drive')

    def upload_rows(
        self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str, drive: Any
    ) -> None:
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            try:
                if not Path(r['file']).is_file():
                    raise ServiceError('file_missing')
                old_note = r.get('note', '')
                r['uploaded'] = (
                    sync_local(r['file'], s['sync_path'], iso)
                    if s['drive_mode'] == 'sync'
                    else upload_drive(r['file'], s, iso, self.token, r['id'], drive=drive)
                )
                r['status'] = 'uploaded'
                r['error_kind'] = ''
                r['error_detail'] = ''
                r['note'] = (
                    'Copiado para a pasta do Google Drive (o Drive envia para a internet sozinho).'
                    if s['drive_mode'] == 'sync'
                    else 'Enviado ao Google Drive.'
                )
                if r.get('export_warning'):
                    r['note'] = old_note + ' | ' + r['note']
            except (ServiceError, OSError) as e:
                r['status'] = 'upload_error'
                r['error_kind'] = e.kind if isinstance(e, ServiceError) else 'drive_failed'
                r['error_detail'] = technical_details(e)
                detail = (
                    str(e)
                    if isinstance(e, ServiceError)
                    else 'O envio falhou. O documento continua no computador.'
                )
                old = r.get('note', '') if r.get('export_warning') else ''
                r['note'] = old if detail in old else ' | '.join(filter(None, [old, detail]))
            self.emit(r)
