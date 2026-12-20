""" "Buscar receitas": the YouTube details for the batch, then each recipe through the pipeline."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

from receitas.documents.variables import VariableLibrary
from receitas.domain.parsing import left_out, parse_email
from receitas.domain.review import eligible_for_export
from receitas.errors import technical_details
from receitas.services.components import Components
from receitas.services.http import Cancelled, ServiceError
from receitas.services.pace import YOUTUBE
from receitas.services.pipeline import ReadContext, read_recipe, search_settings
from receitas.services.youtube import youtube
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.state import AppBase, Row, window


class SearchMixin(AppBase):
    """Fetching recipes."""

    def process(self) -> None:
        if self.root.grab_current() is not None:
            return
        if self.busy or not self.check_edits():
            return
        pasted = self.input.get('1.0', 'end')
        if pasted.strip():
            if parse_email(pasted)[0] or not left_out(pasted):
                if not self.add():
                    return
            # Only a playlist or clip link left in the box (from the last paste): it stays there,
            # and the recipes already on the list are searched as usual.

        missing = not all(self.keys.get(k) for k in ('YOUTUBE_API_KEY', 'GROQ_API_KEY'))
        if missing and any(r['status'] in ('pending', 'error') for r in self.rows):
            if self.settings['auto_generate']:
                if not feedback.ask(
                    window(self),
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
                    window(self),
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

    # --- fetching recipes ---------------------------------------------------------
    def process_worker(self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str) -> None:
        """Fetch the YouTube details for the batch, then read each recipe in a small thread pool.

        The reading itself lives in ``services/pipeline.py`` (no Tk); here we only run it and turn
        the results into events for the window.
        """
        s['_cancel'] = self.stop
        YOUTUBE.reset()  # a pause YouTube asked for in an earlier search gets a fresh chance
        settings, ask_later = search_settings(s)
        s.update(settings)
        components = Components(self.home) if s['listen_videos'] else None
        try:
            snippets = youtube([r['id'] for r in rows], k.get('YOUTUBE_API_KEY', ''), cancel=self.stop)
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
        ctx = ReadContext(
            settings=s,
            groq_key=k.get('GROQ_API_KEY', ''),
            youtube_key=k.get('YOUTUBE_API_KEY', ''),
            variables=VariableLibrary(self.home).load(),
            home=self.home,
            cancel=self.stop,
            components=components,
            ask_later=ask_later,
            step=lambda vid, text: self.events.put(('step', (vid, text))),
            notice=self.notice,
            report=lambda exc, where: diagnostic(self.home, exc, where),
        )

        def one(r: Row) -> Row:
            return read_recipe(r, snippets.get(r['id']), ctx)

        workers = max(1, min(6, int(s.get('workers', 3))))
        remaining = iter(rows)
        active: dict[Future[Row], str] = {}
        with (
            ThreadPoolExecutor(max_workers=min(8, workers * 2), thread_name_prefix='leitura') as reading_pool,
            ThreadPoolExecutor(max_workers=workers, thread_name_prefix='receita') as pool,
        ):
            s['_reading_pool'] = (
                reading_pool if not s.get('cleanup_pass', False) and s.get('parallel_checks', True) else None
            )

            def fill() -> None:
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

    def retry(self, vid: str | None = None, confirm: bool = True) -> None:
        r = self.get(vid)
        if not r or self.busy:
            return
        if confirm and (r['approved'] or r['ingredients'] or r['file']):
            if not feedback.ask(
                window(self),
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
