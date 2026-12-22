"""Sending documents to Google Drive (the synced folder, or the advanced direct upload)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from receitas.errors import technical_details
from receitas.services.drive import PARALLEL_UPLOADS, DirectWave, Permission, api_error, sign_in, sync_local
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
        # One sign-in for the whole batch, renewed here (once) before any document goes.
        drive = None
        if s['drive_mode'] == 'api':
            try:
                permission = sign_in(s, self.token)
                drive = permission.client()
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
            if drive is None:
                self.upload_rows(rows, s, k, iso, drive)
            else:
                self.upload_direct(rows, s, iso, drive, permission)
        finally:
            if drive is not None:
                try:
                    drive.close()
                except Exception as exc:
                    diagnostic(self.home, exc, 'encerrar Drive')

    def upload_rows(
        self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str, drive: Any
    ) -> None:
        """The Google Drive for desktop folder: a quick local copy each, one after the other."""
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            try:
                if not Path(r['file']).is_file():
                    raise ServiceError('file_missing')
                sent = sync_local(r['file'], s['sync_path'], iso)
            except (ServiceError, OSError) as e:
                self.upload_failed(r, e)
            else:
                self.upload_done(r, sent, s)
            self.emit(r)

    def upload_direct(
        self, rows: list[Row], s: dict[str, Any], iso: str, drive: Any, permission: Permission
    ) -> None:
        """Envio direto: the folders found once, then a few documents sent at the same time.

        Only this coordinating thread saves the progress and tells the window (``emit``); the
        helpers just send. Pausar lets the documents already on their way finish."""
        wave = DirectWave(s, iso, Path(self.token).parent, permission.client)
        total = len(rows)
        self.events.put(('working', f'Enviando para o Google Drive (1 de {total})…'))
        try:
            wave.prepare(drive)
        except Exception as exc:
            error = api_error(exc)
            for r in rows:
                self.upload_failed(r, error)
                self.emit(r)
            self.notice(error.kind)
            return

        def send(r: Row) -> str:
            if self.stop.is_set():
                return ''
            if not Path(r['file']).is_file():
                raise ServiceError('file_missing')
            return wave.send(r['file'], r['id'])

        done = 0
        try:
            with ThreadPoolExecutor(
                max_workers=min(PARALLEL_UPLOADS, total), thread_name_prefix='drive'
            ) as pool:
                jobs = {pool.submit(send, r): r for r in rows}
                for job in as_completed(jobs):
                    r = jobs[job]
                    try:
                        sent = job.result()
                    except (ServiceError, OSError) as e:
                        self.upload_failed(r, e)
                    else:
                        if not sent:
                            continue  # paused before it started: it stays ready to send
                        self.upload_done(r, sent, s)
                    done += 1
                    if done < total:
                        self.events.put(('working', f'Enviando para o Google Drive ({done + 1} de {total})…'))
                    self.emit(r)
        finally:
            wave.close()

    def upload_done(self, r: Row, sent: str, s: dict[str, Any]) -> None:
        old_note = r.get('note', '')
        r['uploaded'] = sent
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

    def upload_failed(self, r: Row, e: Exception) -> None:
        r['status'] = 'upload_error'
        r['error_kind'] = e.kind if isinstance(e, ServiceError) else 'drive_failed'
        r['error_detail'] = technical_details(e)
        detail = (
            str(e) if isinstance(e, ServiceError) else 'O envio falhou. O documento continua no computador.'
        )
        old = r.get('note', '') if r.get('export_warning') else ''
        r['note'] = old if detail in old else ' | '.join(filter(None, [old, detail]))
