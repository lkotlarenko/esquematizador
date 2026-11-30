"""Background jobs (fetch, generate, upload, update) and their event loop bridge to Tk."""

import copy
import queue
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from tkinter import messagebox

from receitas.documents.updater import snapshot, update_ingredient_section
from receitas.documents.writer import save_document
from receitas.domain.review import eligible_for_export, needs_warning
from receitas.services.drive import connect_drive, sync_local, upload_drive
from receitas.services.groq import extract
from receitas.services.http import Cancelled, ServiceError
from receitas.services.transcript import fallback
from receitas.services.youtube import youtube
from receitas.storage.files import atomic_json
from receitas.storage.recovery import diagnostic


class WorkersMixin:
    def pause(self):
        self.stop.set()
        self.stopbtn.configure(state='disabled')
        self.status.set('Pausando… as receitas que já estavam em andamento terminam em instantes.')

    def update_document(self):
        r = self.get()
        if not r or not r.get('file') or self.busy:
            return
        if not self.save_review():
            return
        if not r['ingredients'].strip():
            messagebox.showwarning('Lista vazia', 'Preencha os ingredientes antes de atualizar.')
            return
        if not (r.get('document_dirty') or r.get('export_warning')):
            return
        remote = r.get('uploaded', '')
        detail = (
            '\nA cópia sincronizada também será atualizada se a lista original corresponder.'
            if remote and not remote.startswith(('http://', 'https://'))
            else '\nA versão no Google Drive não será substituída automaticamente; atualize-a manualmente.'
            if remote
            else ''
        )
        if not messagebox.askyesno(
            'Atualizar documento',
            'Confirmar que você conferiu os ingredientes? O aplicativo substituirá SOMENTE a lista de ingredientes e removerá o alerta. O modo de preparo e o restante do documento serão preservados. Uma cópia de segurança será criada.'
            + detail
            + '\n\nFeche o documento no Word antes de continuar.',
            parent=self.root,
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
                backup = update_ingredient_section(r['file'], r, backup_dir, bullets=s['ingredient_bullets'])
            except Exception as exc:
                diagnostic(self.home, exc, 'atualizar documento')
                r['note'] = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    else 'Não foi possível atualizar o documento. Feche o Word, confira permissões e espaço em disco e tente novamente.'
                )
                self.events.put(('notice', r['note']))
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
                            update_ingredient_section(
                                remote, r, backup_dir / 'drive', bullets=s['ingredient_bullets']
                            )
                    except Exception as exc:
                        diagnostic(self.home, exc, 'atualizar cópia Drive')
                        remote_issue = (
                            'A cópia sincronizada não foi alterada. Feche o Word, abra a cópia do Drive e atualize a lista manualmente: '
                            + remote
                        )
            r.update(
                approved=True,
                export_warning=False,
                status='uploaded' if remote else 'saved',
                remote_update_required=bool(remote_issue),
                note='Ingredientes atualizados. Cópia de segurança: '
                + backup
                + (' | ' + remote_issue if remote_issue else ''),
            )
            r.update(snapshot(r, bullets=s['ingredient_bullets']))
            self.emit(r)
            if remote_issue:
                self.events.put(('notice', remote_issue))

    def start(self, items, worker):
        if self.busy or not items or not self.check_edits() or not self.ensure_history_saved():
            self.auto_after_process = False
            self.auto_after_export = False
            return
        self.active_ids = set()
        self.worker_notices = []
        self.busy = True
        self.tree.configure(selectmode='browse')
        self.progress_failed = False
        self.stage = worker.__name__
        self.stop.clear()
        self.completed_count = 0
        self.progress.configure(maximum=len(items), value=0)
        self.status.set(
            {
                'process_worker': f'Buscando {len(items)} receita(s)…',
                'export_worker': f'Criando {len(items)} documento(s)…',
                'upload_worker': f'Enviando {len(items)} documento(s)…',
                'update_worker': 'Atualizando documento…',
            }.get(self.stage, 'Processando…')
        )
        self.input.configure(state='disabled')
        self.ingredients.configure(state='disabled')
        for w in self.lockables:
            w.configure(state='disabled')
        self.exportbtn.pack_forget()
        self.stopbtn.pack(side='right', before=self.activity_label)
        self.stopbtn.configure(state='normal')
        snapshots = copy.deepcopy(items)
        settings = copy.deepcopy(self.settings)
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
                self.events.put(
                    (
                        'notice',
                        str(e)
                        if isinstance(e, ServiceError)
                        else 'Erro inesperado. Os documentos já salvos foram preservados. Consulte runtime.log em Mais opções → Abrir pasta de dados. ('
                        + type(e).__name__
                        + ')',
                    )
                )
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
            self.events.put(
                (
                    'history_failed',
                    'Não foi possível salvar o histórico. Confira o espaço em disco e as permissões. Os resultados desta sessão ainda estão na tela; use Salvar histórico em Mais opções após corrigir o problema.',
                )
            )
        self.events.put(('row', r))

    def process_worker(self, rows, s, k, iso):
        try:
            snippets = youtube([r['id'] for r in rows], k.get('YOUTUBE_API_KEY'), cancel=self.stop)
        except Cancelled:
            return
        except ServiceError as e:
            for r in rows:
                if self.stop.is_set():
                    break
                r.update(
                    status='error',
                    note=str(e)
                    + (
                        ' Lista e documento anteriores preservados.'
                        if r.get('ingredients') or r.get('file')
                        else ''
                    ),
                )
                if not r.get('ingredients') and not r.get('file'):
                    r.update(extraction_status='error', approved=False)
                self.emit(r)
            return

        def one(r):
            sn = snippets.get(r['id'])
            previous = copy.deepcopy(r)
            try:
                if not sn:
                    raise ServiceError('Vídeo indisponível, privado ou removido.')
                r.update(
                    channel=sn.get('channelTitle', ''),
                    description=sn.get('description', ''),
                    video_title=sn.get('title', ''),
                    source_kind='description',
                    transcript='',
                    issues=[],
                )
                if not r['name']:
                    r['name'] = r['video_title']
                result = extract(r, s, k.get('GROQ_API_KEY'))
                result = fallback(r, result, s, k.get('GROQ_API_KEY'), extract)
                if not result['ingredients'] and previous.get('ingredients'):
                    raise ServiceError(
                        'Nova extração sem ingredientes; lista anterior preservada. Confira o vídeo e tente novamente.'
                    )
                r.update(result)
                if not r['channel'] or not r['name']:
                    r['status'] = 'review'
                    r['note'] += ' | Nome ou canal ausente.'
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
                        ' | Nova busca concluída. Confira e clique em Atualizar documento para aplicar.'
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
                    r.update(status='error', note=str(e) + ' Lista e documento anteriores preservados.')
                else:
                    r.update(status='error', note=str(e), approved=False)
            except Exception as e:
                diagnostic(self.home, e, 'extração')
                r.update(previous)
                r.update(
                    status='error',
                    note='Falha inesperada na extração. Consulte runtime.log na pasta de dados ('
                    + type(e).__name__
                    + ').',
                )
            if r['status'] in ('grounded', 'review') or (
                r['status'] == 'error' and not (previous.get('ingredients') or previous.get('file'))
            ):
                r['extraction_status'] = r['status']
            return r

        workers = max(1, min(6, int(s.get('workers', 3))))
        remaining = iter(rows)
        active = {}
        completed = 0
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
                self.events.put(
                    ('working', f'{completed}/{len(rows)} concluídas · {len(active)} em andamento')
                )
                done, _ = wait(active, return_when=FIRST_COMPLETED)
                for future in done:
                    active.pop(future)
                    self.emit(future.result())
                    completed += 1
                fill()

    def process(self):
        if self.root.grab_current() is not None:
            return
        if self.busy or not self.check_edits():
            return
        if self.input.get('1.0', 'end').strip() and not self.add():
            return
        if not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY')) and any(
            r['status'] in ('pending', 'error') for r in self.rows
        ):
            if self.settings['auto_generate']:
                if not messagebox.askyesno(
                    'Chaves de API ausentes',
                    'Uma ou mais chaves não foram configuradas. As receitas poderão ficar sem ingredientes e receberão CONFERIR LISTA:. Gerar assim mesmo?',
                    parent=self.root,
                ):
                    return
            else:
                if messagebox.askyesno(
                    'Chaves de API',
                    'Uma ou mais chaves de API não foram configuradas. Abrir o guia de configuração?',
                    parent=self.root,
                ):
                    self.onboarding()
                return
        rows = [r for r in self.rows if r['status'] in ('pending', 'error') and not r['file']]
        if not rows:
            if self.settings['auto_generate'] and any(eligible_for_export(r, True) for r in self.rows):
                self.export()
                return
            messagebox.showinfo(
                'Tudo em dia',
                'Não há links pendentes. Para refazer uma lista, selecione a receita e use Refazer extração.',
            )
            return
        self.auto_after_process = self.settings['auto_generate']
        self.start(rows, self.process_worker)

    def retry(self):
        r = self.get()
        if not r:
            return
        if r['approved'] or r['ingredients'] or r['file']:
            if not messagebox.askyesno(
                'Refazer extração',
                'A busca substituirá a lista no aplicativo se encontrar ingredientes. Documentos existentes serão preservados até você confirmar Atualizar documento. Continuar?',
            ):
                return
        if not self.check_edits():
            return
        self.auto_after_process = self.settings['auto_generate']
        self.start([r], self.process_worker)

    def export_worker(self, rows, s, k, iso):
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            try:
                warning = needs_warning(r)
                r['file'] = save_document(
                    r,
                    s['template'],
                    iso,
                    s['output'],
                    automatic=s['auto_generate'],
                    author=s['author'],
                    formatting=s,
                )
                r['status'] = 'saved'
                r['export_warning'] = warning
                r.update(snapshot(r, bullets=s['ingredient_bullets']))
                if not warning:
                    r['note'] = 'Documento local criado.'
            except Exception as exc:
                diagnostic(self.home, exc, 'exportação')
                r['status'] = 'save_error'
                r['note'] = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    else 'Não foi possível salvar o documento. Confira espaço, permissões e pasta local; tente Gerar restantes/aprovadas.'
                )
            self.emit(r)

    def export(self):
        if self.busy or not self.check_edits():
            return
        rows = [r for r in self.rows if eligible_for_export(r, self.settings['auto_generate'])]
        if not rows:
            messagebox.showinfo(
                'Gerar documentos',
                'Não há receitas prontas para gerar. Busque ingredientes ou aprove as listas primeiro.',
            )
            return
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and rows
        )
        self.start(rows, self.export_worker)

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
                        note=(r.get('note', '') + ' | ' if r.get('export_warning') else '') + str(exc),
                    )
                    self.emit(r)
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
                    raise ServiceError('Documento local não encontrado.')
                old_note = r.get('note', '')
                r['uploaded'] = (
                    sync_local(r['file'], s['sync_path'], iso)
                    if s['drive_mode'] == 'sync'
                    else upload_drive(r['file'], s, iso, self.token, r['id'], drive=drive)
                )
                r['status'] = 'uploaded'
                r['note'] = (
                    'Copiado para pasta sincronizada (envio à nuvem depende do Drive).'
                    if s['drive_mode'] == 'sync'
                    else 'Arquivo enviado ao Google Drive.'
                )
                if r.get('export_warning'):
                    r['note'] = old_note + ' | ' + r['note']
            except (ServiceError, OSError) as e:
                r['status'] = 'upload_error'
                detail = (
                    str(e) if isinstance(e, ServiceError) else 'Falha ao copiar. Documento local preservado.'
                )
                old = r.get('note', '') if r.get('export_warning') else ''
                r['note'] = old if detail in old else ' | '.join(filter(None, [old, detail]))
            self.emit(r)

    def upload(self):
        if self.settings['drive_mode'] == 'off':
            messagebox.showinfo('Google Drive', 'Escolha o modo de envio em Configurações.')
            return
        rows = [r for r in self.rows if r['file'] and not r['uploaded'] and not r.get('document_dirty')]
        if not rows:
            messagebox.showinfo(
                'Google Drive', 'Não há documentos prontos para envio. Atualize primeiro as listas editadas.'
            )
            return
        self.start(rows, self.upload_worker)

    def poll(self):
        try:
            for _ in range(24):
                kind, val = self.events.get_nowait()
                if kind == 'row':
                    self.active_ids.discard(val['id'])
                    old = self.get(val['id'])
                    old.update(val)
                    self.refresh()
                    self.completed_count += 1
                    if self.settings.get('reduce_motion'):
                        self.progress['value'] = self.completed_count
                    if self.current == val['id']:
                        self.load_editor(self.current)
                elif kind == 'active':
                    self.active_ids.add(val)
                    self.refresh()
                elif kind == 'working':
                    self.status.set(
                        {
                            'process_worker': 'Buscando: ',
                            'export_worker': 'Gerando: ',
                            'upload_worker': 'Enviando: ',
                            'update_worker': 'Atualizando: ',
                        }.get(self.stage, 'Processando: ')
                        + val
                    )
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
                    self.tree.configure(selectmode='browse')
                    self.stopbtn.configure(state='disabled')
                    self.ingredients.configure(state='normal')
                    self.input.configure(state='normal')
                    for w in self.lockables:
                        w.configure(state='normal')
                    self.historybox.configure(state='readonly')
                    sel = self.tree.selection()
                    self.load_editor(sel[0] if sel else self.current)
                    n = sum(
                        r['status'] in ('review', 'error', 'save_error', 'upload_error')
                        or r.get('export_warning', False)
                        or r.get('document_dirty')
                        or r.get('remote_update_required')
                        or (r['status'] == 'grounded' and not self.settings['auto_generate'])
                        for r in self.rows
                    )
                    saved = sum(bool(r['file']) for r in self.rows)
                    self.status.set(
                        (
                            'Etapa com falhas. '
                            if self.progress_failed
                            else 'Pausado. '
                            if self.stop.is_set()
                            else 'Etapa concluída. '
                        )
                        + f'{n} para conferir ou com erro · {saved} documentos.'
                    )
                    self.refresh_history()
                    self.update_controls()
                    if self.worker_notices:
                        notice = '\n\n'.join(self.worker_notices)
                        self.worker_notices = []
                        self.root.after_idle(
                            lambda text=notice: messagebox.showwarning('Atenção', text, parent=self.root)
                        )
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
        except OSError:
            messagebox.showerror(
                'Erro ao salvar histórico',
                'Não foi possível gravar o histórico local. Confira o espaço em disco.',
            )
        finally:
            if not getattr(self, 'closed', False):
                self.poll_id = self.root.after(80, self.poll)
