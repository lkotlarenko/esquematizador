"""Listening to videos without a list: the one-time question, background download and updates."""

import os
import threading

from receitas.errors import RETRY, AppError
from receitas.services.components import Components
from receitas.services.listen import prune_temp
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback

PIECES_SIZE = 'cerca de 60 MB'


class ListeningMixin:
    def listening_wanted(self):
        return bool(
            self.settings.get('transcript_fallback', True) and self.settings.get('listen_videos', True)
        )

    @staticmethod
    def offline():
        """Tests and offline demos never download anything (same switch as the video thumbnails)."""
        return bool(os.environ.get('ESQUEMATIZADOR_OFFLINE'))

    def listening_startup(self):
        """At startup: delete leftover audio and, if the pieces exist, refresh them quietly."""
        prune_temp(self.home)
        Components(self.home).clean_leftovers()
        self.migrate_audio_consent()
        if not self.offline() and self.listening_allowed() and Components(self.home).ready():
            threading.Thread(target=Components(self.home).update, daemon=True).start()

    def listening_allowed(self):
        """Audio may be transcribed (she said yes once, or chose it in Configurações)."""
        return self.listening_wanted() and self.settings.get('auto_transcribe_audio', False)

    def consent_pending(self):
        return self.listening_wanted() and not self.settings.get('audio_consent_asked', False)

    def migrate_audio_consent(self):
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

    def save_audio_choice(self, allowed):
        self.settings.update(auto_transcribe_audio=bool(allowed), audio_consent_asked=True)
        if allowed:
            self.settings.update(listen_videos=True, transcript_fallback=True)
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError as exc:
            diagnostic(self.home, exc, 'configurações')

    def offer_transcription(self, rows):
        """Asked once, the first time a video really has no list. ``rows``: those recipes."""
        if not rows or not self.consent_pending() or getattr(self, 'asking_consent', False):
            return None
        self.asking_consent = True
        try:
            n = len(rows)
            which = 'Um vídeo não tinha' if n == 1 else f'{n} vídeos não tinham'
            accepted = feedback.choose(
                self,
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

        def listen_again(error=None):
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

    def download_listening_pieces(self, done=None):
        """Download in the background; a toast says when it's ready (or what went wrong)."""
        if getattr(self, 'pieces_downloading', False) or self.offline():
            return
        self.pieces_downloading = True
        self.toast('Baixando as peças para ouvir os vídeos… pode continuar usando o programa.', 'info')
        results = []

        def run():
            try:
                Components(self.home).install()
                results.append(None)
            except AppError as exc:
                results.append(exc)
            except Exception as exc:
                diagnostic(self.home, exc, 'baixar peças')
                results.append(AppError('components_failed', detail=type(exc).__name__))

        def check():
            if not results:
                self.root.after(300, check)
                return
            self.pieces_downloading = False
            error = results[0]
            if error is None:
                self.settings['listen_videos'] = True
                self.toast('Peças prontas ✓ Os próximos vídeos sem lista serão ouvidos.')
            else:
                feedback.show_error(
                    self, error, actions={RETRY: lambda: self.download_listening_pieces(done)}
                )
            if done:
                done(error)

        threading.Thread(target=run, daemon=True).start()
        self.root.after(300, check)
