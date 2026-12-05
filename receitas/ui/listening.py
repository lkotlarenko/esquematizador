"""Listening to videos without a list: the one-time question, background download and updates."""

import os
from collections.abc import Callable

from receitas.errors import RETRY, AppError
from receitas.services.components import Components
from receitas.services.listen import prune_temp
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.background import run_in_background
from receitas.ui.state import AppBase, Row, window


class ListeningMixin(AppBase):
    """Listening to videos without a written list: consent, pieces download, upkeep."""

    def listening_wanted(self) -> bool:
        return bool(
            self.settings.get('transcript_fallback', True) and self.settings.get('listen_videos', True)
        )

    @staticmethod
    def offline() -> bool:
        """Tests and offline demos never download anything (same switch as the video thumbnails)."""
        return bool(os.environ.get('ESQUEMATIZADOR_OFFLINE'))

    def listening_startup(self) -> None:
        """At startup: delete leftover audio and tidy the pieces' folder.

        Nothing is downloaded here: the pieces are refreshed only while a search she started
        needs them (``services/listen.py``). A program that downloads and runs new programs by
        itself in the background is what antivirus programs flag as a "downloader"."""
        prune_temp(self.home)
        Components(self.home).clean_leftovers()
        self.migrate_audio_consent()

    def consent_pending(self) -> bool:
        return self.listening_wanted() and not self.settings.get('audio_consent_asked', False)

    def migrate_audio_consent(self) -> None:
        """Older versions asked before downloading the pieces: keep that answer, never ask again."""
        if self.settings.get('audio_consent_asked', False):
            return
        pieces = Components(self.home)
        asked_before = bool(pieces.state().get('asked'))
        if pieces.ready() or (asked_before and self.settings.get('listen_videos', True)):
            self.settings.update(auto_transcribe_audio=True, audio_consent_asked=True)
        elif asked_before:
            self.settings.update(auto_transcribe_audio=False, audio_consent_asked=True)
        else:
            return
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError:
            pass

    def save_audio_choice(self, allowed: bool) -> None:
        self.settings.update(auto_transcribe_audio=bool(allowed), audio_consent_asked=True)
        if allowed:
            self.settings.update(listen_videos=True, transcript_fallback=True)
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError as exc:
            diagnostic(self.home, exc, 'configurações')

    def offer_transcription(self, rows: list[Row]) -> bool | None:
        """Asked once, the first time a video really has no list. ``rows``: those recipes."""
        if not rows or not self.consent_pending() or getattr(self, 'asking_consent', False):
            return None
        self.asking_consent = True
        try:
            n = len(rows)
            which = 'Um vídeo não tinha' if n == 1 else f'{n} vídeos não tinham'
            accepted = feedback.choose(
                window(self),
                'Ouvir o vídeo para achar os ingredientes?',
                f'{which} a lista de ingredientes na descrição.\n\n'
                'Com a transcrição automática, o programa ouve o áudio do vídeo, escreve o que foi falado e '
                'separa os ingredientes. Fica bem mais certinho do que só pelas legendas.\n\n'
                'O áudio vai para a Groq (o mesmo serviço que já lê as descrições) e é apagado logo depois. '
                'Você só precisa responder uma vez.',
                [
                    ('Usar transcrição automática (recomendado para melhor qualidade)', True, 'primary'),
                    ('Agora não', False, 'ghost'),
                ],
                icon='sparkle',
                escape=False,
            )
        finally:
            self.asking_consent = False
        accepted = bool(accepted)
        self.save_audio_choice(accepted)
        if not accepted:
            for r in rows:
                r['audio_offer'] = False
            self.toast(
                'Tudo bem. Dá para ligar quando quiser em Configurações → Inteligência artificial.', 'info'
            )
            return False
        ids = [r['id'] for r in rows]

        def listen_again(error: BaseException | None = None) -> None:
            again = [r for r in (self.get(i) for i in ids) if r and not r.get('file') and not self.busy]
            if error is None and again:
                for r in again:
                    r.update(status='pending', audio_offer=False)
                self.toast('Ouvindo os vídeos sem lista… ♡', 'info')
                self.start(again, self.process_worker)

        if Components(self.home).ready() or self.offline():
            self.root.after(200, listen_again)
        else:
            self.download_listening_pieces(done=listen_again)
        return True

    def download_listening_pieces(self, done: Callable[[BaseException | None], object] | None = None) -> None:
        """Download in the background; a toast says when it's ready (or what went wrong)."""
        if getattr(self, 'pieces_downloading', False) or self.offline():
            return
        self.pieces_downloading = True
        self.toast('Baixando as peças para ouvir os vídeos… pode continuar usando o programa.', 'info')

        def finished(_result: object, error: BaseException | None) -> None:
            self.pieces_downloading = False
            if error is not None and not isinstance(error, AppError):
                diagnostic(self.home, error, 'baixar peças')
                error = AppError('components_failed', detail=type(error).__name__)
            if error is None:
                self.settings['listen_videos'] = True
                self.toast('Peças prontas ✓ Os próximos vídeos sem lista serão ouvidos.')
            else:
                feedback.show_error(
                    window(self), error, actions={RETRY: lambda: self.download_listening_pieces(done)}
                )
            if done:
                done(error)

        run_in_background(window(self), lambda: Components(self.home).install(), finished, poll_ms=300)
