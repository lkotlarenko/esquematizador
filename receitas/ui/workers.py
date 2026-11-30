"""Background jobs (fetch, create documents, upload, update) and their bridge to the window.

Workers never touch Tk: they put events on a queue that ``poll`` reads every 80 ms.
Each finished recipe is saved to the day's history immediately.
"""

import copy
import json
import queue
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date
from pathlib import Path

from receitas.documents.templates import list_style
from receitas.documents.updater import snapshot, update_ingredient_section
from receitas.documents.writer import save_document
from receitas.domain.review import ATTENTION, LOOK, READY, card_state, eligible_for_export, needs_warning
from receitas.errors import technical_details
from receitas.services.drive import connect_drive, sync_local, upload_drive
from receitas.services.groq import extract
from receitas.services.http import Cancelled, ServiceError
from receitas.services.transcript import fallback
from receitas.services.youtube import youtube
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback

STAGE_TITLES = {
    'process_worker': ('Buscando receitas', 'Buscando {done} de {total} receitas…'),
    'export_worker': ('Criando documentos', 'Criando {done} de {total} documentos…'),
    'upload_worker': ('Enviando ao Google Drive', 'Enviando {done} de {total} documentos…'),
    'update_worker': ('Atualizando o documento', 'Atualizando o documento…'),
}


class WorkersMixin:
    def pause(self):
        self.stop.set()
        self.stopbtn.configure(state='disabled')
        self.activity.set('Pausando… as receitas que já começaram terminam em instantes.')

    def notice(self, kind='', message=''):
        """Called from worker threads: remember a problem to explain when the batch ends."""
        self.events.put(('notice', {'kind': kind, 'message': message}))

    # --- updating an existing document ---------------------------------------
    def update_document(self):
        r = self.get()
        if not r or not r.get('file') or self.busy:
            return
        if not self.save_review():
            return
        if not r['ingredients'].strip():
            self.inform('A lista está vazia', 'Escreva os ingredientes antes de atualizar o documento.')
            return
        if not (r.get('document_dirty') or r.get('export_warning')):
            return
        remote = r.get('uploaded', '')
        extra = (
            '\n\nA cópia na pasta do Google Drive também será atualizada.'
            if remote and not remote.startswith(('http://', 'https://'))
            else '\n\nA cópia que está no Google Drive (na internet) não muda sozinha: depois atualize por lá também.'
            if remote
            else ''
        )
        if not feedback.ask(
            self,
            'Atualizar o documento?',
            'Vou trocar somente a lista de ingredientes no Word e tirar o aviso "CONFERIR LISTA". '
            'O modo de preparo e o resto do texto ficam como estão, e guardo uma cópia de segurança antes.'
            + extra
            + '\n\nAntes de continuar, feche o documento no Word.',
            confirm='Atualizar documento',
            cancel='Agora não',
        ):
            return
        if 'document_ingredients' not in r:
            r.update(snapshot(r))
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and not r.get('uploaded')
        )
        self.start([r], self.update_worker)

    def update_worker(self, rows, s, k, iso):
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name']))
            try:
                backup_dir = self.home / 'document-backups' / iso
                backup = update_ingredient_section(r['file'], r, backup_dir)
            except Exception as exc:
                diagnostic(self.home, exc, 'atualizar documento')
                if isinstance(exc, ValueError):
                    r['note'] = str(exc)
                    self.notice(message=str(exc))
                else:
                    r['note'] = 'Não consegui atualizar o documento.'
                    self.notice('disk')
                self.emit(r)
                continue
            remote = r.get('uploaded', '')
            remote_issue = ''
            if remote:
                if remote.startswith(('http://', 'https://')):
                    remote_issue = 'Atualize a lista também no documento do Google Drive: ' + remote
                else:
                    try:
                        if Path(remote).resolve() != Path(r['file']).resolve():
                            update_ingredient_section(remote, r, backup_dir / 'drive')
                    except Exception as exc:
                        diagnostic(self.home, exc, 'atualizar cópia Drive')
                        remote_issue = (
                            'A cópia na pasta do Google Drive não mudou. Feche o Word, abra a cópia do Drive '
                            'e atualize a lista à mão: ' + remote
                        )
            r.update(
                approved=True,
                export_warning=False,
                error_kind='',
                error_detail='',
                status='uploaded' if remote else 'saved',
                remote_update_required=bool(remote_issue),
                note='Ingredientes atualizados. Cópia de segurança guardada em: '
                + backup
                + (' | ' + remote_issue if remote_issue else ''),
            )
            r.update(snapshot(r))  # the document keeps its own list style
            self.emit(r)
            if remote_issue:
                self.notice(message=remote_issue)

    # --- running a batch in the background ----------------------------------------
    def start(self, items, worker):
        if self.busy or not items or not self.check_edits() or not self.ensure_history_saved():
            self.auto_after_process = False
            self.auto_after_export = False
            return
        self.active_ids = set()
        self.worker_notices = []
        self.batch_ids = []
        self.busy = True
        self.summary = None
        self.progress_failed = False
        self.stage = worker.__name__
        self.stage_total = len(items)
        self.stop.clear()
        self.completed_count = 0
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

        def run():
            try:
                worker(snapshots, settings, keys, iso)
            except Exception as e:
                diagnostic(self.home, e, 'processamento')
                self.notice(e.kind if isinstance(e, ServiceError) else 'unexpected')
            finally:
                self.events.put(('done', None))

        threading.Thread(target=run, daemon=True).start()

    def emit(self, r):
        # Only the background coordinator calls this; fsync never blocks Tk's event loop.
        self.checkpoint_index[r['id']].update(r)
        try:
            atomic_json(self.checkpoint_path, self.checkpoint_rows)
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico')
            self.stop.set()
            self.events.put(('history_failed', {'kind': 'disk', 'message': ''}))
        self.events.put(('row', r))

    # --- fetching recipes ---------------------------------------------------------
    def process_worker(self, rows, s, k, iso):
        s['_cancel'] = self.stop
        try:
            snippets = youtube([r['id'] for r in rows], k.get('YOUTUBE_API_KEY'), cancel=self.stop)
        except Cancelled:
            return
        except ServiceError as e:
            for r in rows:
                if self.stop.is_set():
                    break
                keep = bool(r.get('ingredients') or r.get('file'))
                r.update(
                    status='error',
                    error_kind=e.kind,
                    error_detail=technical_details(e),
                    note=str(e) + (' A lista anterior foi mantida.' if keep else ''),
                )
                if not keep:
                    r.update(extraction_status='error', approved=False)
                self.emit(r)
            self.notice(e.kind)
            return

        def one(r):
            sn = snippets.get(r['id'])
            previous = copy.deepcopy(r)
            try:
                if not sn:
                    raise ServiceError('video_unavailable')
                r.update(
                    channel=sn.get('channelTitle', ''),
                    description=sn.get('description', ''),
                    video_title=sn.get('title', ''),
                    source_kind='description',
                    transcript='',
                    issues=[],
                    error_kind='',
                    error_detail='',
                )
                if not r['name']:
                    r['name'] = r['video_title']
                result = extract(r, s, k.get('GROQ_API_KEY'))
                result = fallback(r, result, s, k.get('GROQ_API_KEY'), extract)
                if not result['ingredients'] and previous.get('ingredients'):
                    raise ServiceError(
                        'bad_response',
                        detail='re-extraction empty',
                        message='A nova busca não achou ingredientes, então mantive a lista anterior.',
                    )
                r.update(result)
                if not r['channel'] or not r['name']:
                    r['status'] = 'review'
                    r['note'] += ' | Falta o nome da receita ou do canal.'
                r['extraction_status'] = r['status']
                if previous.get('file'):
                    # Re-extraction is only a proposed edit when a document exists.
                    # The exported version remains addressable and is never overwritten here.
                    if 'document_ingredients' not in previous:
                        r.update(snapshot(previous))
                    r.update(
                        approved=False,
                        document_dirty=True,
                        status='uploaded' if previous.get('uploaded') else 'saved',
                    )
                    r['note'] += (
                        ' | A nova busca terminou. Confira e clique em Atualizar documento para levar ao Word.'
                    )
                else:
                    r.update(
                        approved=False,
                        file='',
                        uploaded='',
                        export_warning=False,
                        document_dirty=False,
                        remote_update_required=False,
                    )
            except Cancelled:
                # Paused mid-way: keep the recipe exactly as it was so it can be resumed.
                r.clear()
                r.update(previous)
                return r
            except ServiceError as e:
                if previous.get('ingredients') or previous.get('file'):
                    r.update(previous)
                    r.update(
                        status='error',
                        error_kind=e.kind,
                        error_detail=technical_details(e),
                        note=str(e) + ' A lista anterior foi mantida.',
                    )
                else:
                    r.update(
                        status='error',
                        error_kind=e.kind,
                        error_detail=technical_details(e),
                        note=str(e),
                        approved=False,
                    )
            except Exception as e:
                diagnostic(self.home, e, 'extração')
                r.update(previous)
                r.update(
                    status='error',
                    error_kind='unexpected',
                    error_detail=technical_details(e),
                    note='Algo deu errado ao ler esta receita.',
                )
            if r['status'] in ('grounded', 'review') or (
                r['status'] == 'error' and not (previous.get('ingredients') or previous.get('file'))
            ):
                r['extraction_status'] = r['status']
            return r

        workers = max(1, min(6, int(s.get('workers', 3))))
        remaining = iter(rows)
        active = {}
        with (
            ThreadPoolExecutor(max_workers=min(8, workers * 2), thread_name_prefix='leitura') as reading_pool,
            ThreadPoolExecutor(max_workers=workers, thread_name_prefix='receita') as pool,
        ):
            s['_reading_pool'] = (
                reading_pool if not s.get('cleanup_pass', False) and s.get('parallel_checks', True) else None
            )

            def fill():
                while not self.stop.is_set() and len(active) < workers:
                    r = next(remaining, None)
                    if r is None:
                        break
                    active[pool.submit(one, r)] = r['id']
                    self.events.put(('active', r['id']))

            fill()
            while active:
                done, _ = wait(active, return_when=FIRST_COMPLETED)
                for future in done:
                    active.pop(future)
                    self.emit(future.result())
                fill()

    def process(self):
        if self.root.grab_current() is not None:
            return
        if self.busy or not self.check_edits():
            return
        if self.input.get('1.0', 'end').strip() and not self.add():
            return
        missing = not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'))
        if missing and any(r['status'] in ('pending', 'error') for r in self.rows):
            if self.settings['auto_generate']:
                if not feedback.ask(
                    self,
                    'Falta configurar as chaves',
                    'Sem as chaves do YouTube e da Groq eu não consigo ler os ingredientes. '
                    'Os documentos sairão sem a lista, com o aviso CONFERIR LISTA. Quer criar assim mesmo?',
                    confirm='Criar assim mesmo',
                    cancel='Configurar primeiro',
                ):
                    self.settings_window('keys')
                    return
            else:
                if feedback.ask(
                    self,
                    'Falta configurar as chaves',
                    'Para buscar os ingredientes, o programa precisa das chaves do YouTube e da Groq. '
                    'Quer abrir o guia que ensina a criar as duas?',
                    confirm='Abrir o guia',
                ):
                    self.onboarding()
                return
        rows = [r for r in self.rows if r['status'] in ('pending', 'error') and not r['file']]
        if not rows:
            if self.settings['auto_generate'] and any(eligible_for_export(r, True) for r in self.rows):
                self.export()
                return
            if self.rows:
                self.toast('Todas as receitas já foram buscadas ♡', 'info')
            else:
                self.toast('Cole o e-mail com os links primeiro.', 'info')
            return
        self.auto_after_process = self.settings['auto_generate']
        self.start(rows, self.process_worker)

    def failed_rows(self):
        """Recipes whose search stopped with an error (a document already made is not counted)."""
        return [r for r in self.rows if r['status'] == 'error' and not r.get('file')]

    def retry_failed(self):
        rows = self.failed_rows()
        if not rows or self.busy:
            return
        self.dismiss_summary()
        self.auto_after_process = self.settings['auto_generate']
        self.start(rows, self.process_worker)

    def export_one(self, vid=None):
        """Create the document for just this recipe."""
        r = self.get(vid)
        if not r or self.busy or not self.check_edits():
            return
        if r.get('file') or not eligible_for_export(r, self.settings['auto_generate']):
            self.toast('Confira e aprove esta receita antes de criar o documento.', 'info')
            return
        self.auto_after_export = bool(self.settings['auto_upload'] and self.settings['drive_mode'] != 'off')
        self.start([r], self.export_worker)

    def retry(self, vid=None, confirm=True):
        r = self.get(vid)
        if not r or self.busy:
            return
        if confirm and (r['approved'] or r['ingredients'] or r['file']):
            if not feedback.ask(
                self,
                'Buscar esta receita de novo?',
                'Se eu encontrar ingredientes, a lista no programa será trocada. Documentos já criados '
                'só mudam se você clicar em Atualizar documento depois.',
                confirm='Buscar de novo',
            ):
                return
        if not self.check_edits():
            return
        self.auto_after_process = self.settings['auto_generate']
        self.start([r], self.process_worker)

    # --- creating documents -------------------------------------------------------
    def export_worker(self, rows, s, k, iso):
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            try:
                warning = needs_warning(r)
                r['file'] = save_document(
                    r,
                    s['template_data'],
                    iso,
                    s['output'],
                    automatic=s['auto_generate'],
                    author=s['author'],
                    brand=s,
                )
                r['status'] = 'saved'
                r['export_warning'] = warning
                r['error_kind'] = ''
                r['error_detail'] = ''
                r.update(snapshot(r, bullets=list_style(s['template_data']) != 'none'))
                if not warning:
                    r['note'] = 'Documento criado.'
            except Exception as exc:
                diagnostic(self.home, exc, 'exportação')
                r['status'] = 'save_error'
                if isinstance(exc, ValueError):
                    r['error_kind'] = ''
                    r['error_detail'] = ''
                    r['note'] = str(exc)
                else:
                    r['error_kind'] = 'disk'
                    r['error_detail'] = technical_details(exc)
                    r['note'] = 'Não consegui criar o documento.'
            self.emit(r)

    def export(self):
        if self.busy or not self.check_edits():
            return
        rows = self.exportable()
        if not rows:
            self.toast('Nenhuma receita pronta ainda: confira e aprove as listas primeiro.', 'info')
            return
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and rows
        )
        self.start(rows, self.export_worker)

    # --- Google Drive -----------------------------------------------------------------
    def upload_worker(self, rows, s, k, iso):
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

    def upload_rows(self, rows, s, k, iso, drive):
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

    def upload(self):
        if self.settings['drive_mode'] == 'off':
            if feedback.ask(
                self,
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

    # --- end-of-batch summary -----------------------------------------------------------
    def batch_summary(self, rows):
        """Plain-language summary of the recipes touched by the batch that just ended."""
        kinds = [card_state(r).kind for r in rows]
        ready, look, need = kinds.count(READY), kinds.count(LOOK), kinds.count(ATTENTION)
        parts = []
        if ready:
            parts.append(f'{ready} pronta{"s" if ready != 1 else ""}')
        if look:
            parts.append(f'{look} para dar uma olhadinha')
        if need:
            parts.append(f'{need} precisa{"m" if need != 1 else ""} de você')
        return ready, look, need, ' · '.join(parts)

    def finish_batch(self):
        stage = self.stage
        touched = [self.get(i) for i in getattr(self, 'batch_ids', []) if self.get(i)]
        paused = self.stop.is_set()
        ready, look, need, text = self.batch_summary(touched)
        exportable = len(self.exportable())
        notices = self.worker_notices
        self.worker_notices = []
        icon, title = 'check', ''
        if paused:
            pending = sum(r['status'] == 'pending' for r in self.rows)
            icon, title = 'pause', 'Busca pausada'
            text = (
                f'{pending} receita{"s" if pending != 1 else ""} ficou na fila. Clique em Buscar receitas para continuar.'
                if pending
                else 'Clique no botão principal quando quiser continuar.'
            )
        elif stage == 'process_worker':
            total = len(touched)
            icon = 'alert' if need else 'check'
            title = f'Pronto! {total} receita{"s" if total != 1 else ""} buscada{"s" if total != 1 else ""}'
            self.remember_quota(touched)
        elif stage == 'export_worker':
            created = sum(bool(r.get('file')) and r['status'] in ('saved', 'uploaded') for r in touched)
            failed = len(touched) - created
            if not failed:
                self.toast(
                    f'{created} documento{"s" if created != 1 else ""} criado{"s" if created != 1 else ""} ✓',
                    action=self.open_folder,
                    action_label='Abrir pasta',
                )
            else:
                icon, title = (
                    'alert',
                    f'{created} documento{"s" if created != 1 else ""} criado{"s" if created != 1 else ""}',
                )
                text = f'{failed} não deu certo. Toque na receita para entender o que aconteceu.'
        elif stage == 'upload_worker':
            sent = sum(bool(r.get('uploaded')) for r in touched)
            if sent == len(touched):
                self.toast(f'{sent} documento{"s" if sent != 1 else ""} no Google Drive ✓')
            else:
                icon, title = 'alert', 'Alguns documentos não foram para o Drive'
                text = 'Eles continuam salvos no computador. Toque na receita para entender o que aconteceu.'
        elif stage == 'update_worker' and touched and not notices:
            self.toast('Documento atualizado ✓')
        if title:
            self.summary = {
                'icon': icon,
                'title': title,
                'text': text,
                'review': bool(look or need),
                'export': exportable,
                'retry': len(self.failed_rows()) if not paused else 0,
            }
            self.show_summary()
        # Problems that affect the whole batch get the full explanation once.
        kinds = [n['kind'] for n in notices if n.get('kind')]
        messages = [n['message'] for n in notices if n.get('message') and not n.get('kind')]
        if kinds:
            row = touched[0] if len(touched) == 1 else None
            self.root.after_idle(lambda: feedback.show_error(self, kinds[0], actions=self.error_actions(row)))
        elif messages:
            self.root.after_idle(
                lambda: self.inform('Atenção', '\n\n'.join(dict.fromkeys(messages)), icon='alert')
            )

    def show_summary(self):
        s = self.summary
        c = self.colors
        tone = c['attention_ink'] if s['icon'] == 'alert' else c['accent']
        self.summary_icon.configure(image=self.icon(s['icon'], 28, tone))
        self.summary_title.set(s['title'])
        self.summary_text.set(s['text'])
        self.summary_review_btn.pack_forget()
        self.summary_export_btn.pack_forget()
        if s['export']:
            n = s['export']
            self.summary_export_btn.configure(text=f'Criar documento{"s" if n != 1 else ""} ({n})')
            self.summary_export_btn.pack(side='right', padx=(self.px(8), 0))
        if s['review']:
            self.summary_review_btn.pack(side='right', padx=(self.px(8), 0))
        self.summary_retry_btn.pack_forget()
        if s.get('retry'):
            n = s['retry']
            self.summary_retry_btn.configure(text=f'Tentar de novo as que deram erro ({n})')
            self.summary_retry_btn.pack(side='right', padx=(self.px(8), 0))
        self.update_view()

    # --- daily limit -------------------------------------------------------------------
    def quota_state_path(self):
        return self.home / 'limite-diario.json'

    def remember_quota(self, rows):
        """When the daily limit stopped some recipes, offer to retry them once it has renewed."""
        stopped = [r['id'] for r in rows if r.get('error_kind') == 'quota']
        if stopped:
            try:
                atomic_json(
                    self.quota_state_path(),
                    {'when': date.today().isoformat(), 'day': self.iso, 'ids': stopped},
                )
            except OSError:
                pass

    def offer_quota_retry(self, today=None):
        """At startup: the limit renews every day, so yesterday's stopped recipes can go again."""
        path = self.quota_state_path()
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
            when, day, ids = state['when'], state['day'], set(state['ids'])
        except (OSError, ValueError, KeyError, TypeError):
            return False
        if (today or date.today().isoformat()) <= when:
            return False
        try:
            path.unlink()
        except OSError:
            pass
        n = len(ids)

        def retry():
            if self.iso != day:
                self.change_day(day)
            rows = [r for r in self.failed_rows() if r['id'] in ids]
            if rows and not self.busy:
                self.start(rows, self.process_worker)

        self.toast(
            f'O limite de uso renovou. Quer tentar de novo {"as " + str(n) + " receitas" if n != 1 else "a receita"} que parou?',
            'info',
            action=retry,
            action_label='Tentar de novo',
        )
        return True

    # --- the event pump -------------------------------------------------------------------
    def poll(self):
        try:
            for _ in range(24):
                kind, val = self.events.get_nowait()
                if kind == 'row':
                    self.active_ids.discard(val['id'])
                    old = self.get(val['id'])
                    if old is not None:
                        old.update(val)
                    self.batch_ids = getattr(self, 'batch_ids', []) + [val['id']]
                    self.completed_count += 1
                    self.refresh()
                    if self.settings.get('reduce_motion'):
                        self.progress['value'] = self.completed_count
                    _, template = STAGE_TITLES.get(self.stage, ('', ''))
                    if template:
                        self.activity.set(
                            template.format(
                                done=min(self.completed_count + 1, self.stage_total), total=self.stage_total
                            )
                        )
                    if self.current == val['id']:
                        self.load_editor(self.current)
                elif kind == 'active':
                    self.active_ids.add(val)
                    self.refresh()
                elif kind == 'thumb':
                    self.refresh()
                elif kind.startswith('update_'):
                    self.on_update_event(kind, val)
                elif kind == 'working':
                    self.activity.set(str(val))
                elif kind in ('notice', 'history_failed'):
                    self.progress_failed = True
                    if kind == 'history_failed':
                        self.history_unsaved = True
                    if val not in self.worker_notices:
                        self.worker_notices.append(val)
                elif kind == 'done':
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
        except queue.Empty:
            pass
        except OSError as exc:
            diagnostic(self.home, exc, 'histórico')
            feedback.show_error(self, 'disk', actions=self.error_actions())
        finally:
            if not getattr(self, 'closed', False):
                self.poll_id = self.root.after(80, self.poll)
