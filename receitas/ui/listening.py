"""Listening to videos without a list: the one-time question, background download and updates."""

import os
import threading
from datetime import date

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
        if not self.offline() and self.listening_wanted() and Components(self.home).ready():
            threading.Thread(target=Components(self.home).update, daemon=True).start()

    def offer_listening_pieces(self):
        """Before a search: ask once whether to download the pieces (never blocks the search)."""
        pieces = Components(self.home)
        if self.offline() or not self.listening_wanted() or pieces.ready() or pieces.state().get('asked'):
            return False
        pieces.save_state(asked=date.today().isoformat())
        if feedback.ask(
            self,
            'Ouvir os vídeos que não têm a lista?',
            'Quando a descrição não tem os ingredientes, o programa pode ouvir o vídeo e escrever o que foi '
            f'falado. Para isso, ele precisa baixar duas peças extras ({PIECES_SIZE}), uma vez só.\n\n'
            'O áudio do vídeo vai para a Groq (o mesmo serviço que já lê as descrições) e é apagado logo depois.',
            confirm='Baixar agora',
            cancel='Agora não',
        ):
            self.download_listening_pieces()
            return True
        self.settings['listen_videos'] = False
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError:
            pass
        self.toast('Tudo bem. Você pode ligar depois em Configurações → Inteligência artificial.', 'info')
        return False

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
