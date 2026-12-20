"""Video captions (public, Portuguese only), used when a description has no ingredient list."""

from threading import Event
from typing import Any

import requests

from receitas.domain.parsing import ID_RE
from receitas.domain.sanitize import clean_line
from receitas.services.http import Cancelled
from receitas.services.pace import YOUTUBE


class TranscriptUnavailable(Exception):
    """No usable Portuguese captions; the message is plain Portuguese for the recipe card.

    ``blocked`` is True only when YouTube is refusing this connection for a while (its robot check
    or "too many requests"), never for something about this one video. ``detail`` is the short
    technical reason kept for "Copiar detalhes" (no addresses, no paths).
    """

    def __init__(self, message: str, blocked: bool = False, detail: str = '') -> None:
        super().__init__(message)
        self.blocked = blocked
        self.detail = detail


BLOCKED = 'O YouTube pediu uma pausa e não deixou ler as legendas agora.'
NO_CAPTIONS = 'Este vídeo não tem legendas em português.'
AGE = 'Este vídeo tem restrição de idade, e o YouTube não mostra as legendas dele para programas.'
GONE = 'O vídeo não está disponível (pode ter sido apagado ou ficado privado).'
REFUSED = 'O YouTube não entregou as legendas agora.'
OFFLINE = 'A internet oscilou enquanto eu lia as legendas.'

# The library's own names for each situation (``youtube_transcript_api._errors``).
_BLOCKED = {'RequestBlocked', 'IpBlocked', 'TooManyRequests'}
_NONE = {'TranscriptsDisabled', 'NoTranscriptFound', 'NoTranscriptAvailable', 'NotTranslatable'}
_GONE = {'VideoUnavailable', 'InvalidVideoId', 'VideoUnplayable'}


def explain(exc: BaseException) -> TranscriptUnavailable:
    """What a failure of the captions library means, in plain words (pure: tested on its own)."""
    name = type(exc).__name__
    if name in _BLOCKED:
        return TranscriptUnavailable(BLOCKED, blocked=True, detail=f'captions: {name}')
    if name == 'AgeRestricted':
        return TranscriptUnavailable(AGE, detail=f'captions: {name}')
    if name in _NONE:
        return TranscriptUnavailable(NO_CAPTIONS, detail=f'captions: {name}')
    if name in _GONE:
        return TranscriptUnavailable(GONE, detail=f'captions: {name}')
    if isinstance(exc, requests.RequestException):
        return TranscriptUnavailable(OFFLINE, detail=f'captions: {name}')
    status = getattr(getattr(getattr(exc, 'http_error', None), 'response', None), 'status_code', '')
    return TranscriptUnavailable(REFUSED, detail=f'captions: {name} {status}'.strip())


class TimedSession(requests.Session):
    """A session that never waits forever for YouTube."""

    def request(self, *args: Any, **kwargs: Any) -> requests.Response:
        """Every request with a time limit, unless one was given."""
        kwargs.setdefault('timeout', (8, 15))
        return super().request(*args, **kwargs)


def fetch_transcript(video_id: str, cancel: Event | None = None) -> str:
    """The video's Portuguese captions as text; raises TranscriptUnavailable with a plain reason."""
    if not ID_RE.fullmatch(video_id):
        raise TranscriptUnavailable('O link do vídeo parece incompleto.')
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        raise TranscriptUnavailable(
            'A leitura das legendas não está disponível nesta instalação. Instale a versão mais recente do programa.'
        ) from None
    if YOUTUBE.blocked():
        raise TranscriptUnavailable(BLOCKED, blocked=True, detail='captions: skipped, ' + YOUTUBE.blocked())
    try:
        with YOUTUBE.turn(cancel), TimedSession() as session:
            if YOUTUBE.blocked():  # the pause came while this one waited for its turn
                raise TranscriptUnavailable(
                    BLOCKED, blocked=True, detail='captions: skipped, ' + YOUTUBE.blocked()
                )
            # Prefer Brazilian/Portuguese captions. Do not machine-translate the evidence.
            tracks = YouTubeTranscriptApi(http_client=session).list(video_id)
            track = tracks.find_transcript(['pt-BR', 'pt', 'pt-PT'])
            captions = track.fetch()
            lines: list[str] = []
            part: list[str] = []
            count = 0
            for caption in captions:
                text = clean_line(caption.text)
                if not text:
                    continue
                # Only remove exact consecutive duplicates, not repeated ingredients elsewhere.
                if part and part[-1] == text:
                    continue
                part.append(text)
                count += len(text) + 1
                if count > 42000:
                    raise TranscriptUnavailable('As legendas deste vídeo são longas demais.')
                if len(part) >= 4 or text.endswith(('.', '?', '!')):
                    lines.append(' '.join(part))
                    part = []
            if part:
                lines.append(' '.join(part))
        if not lines:
            raise TranscriptUnavailable('As legendas deste vídeo estão vazias.')
        return '\n'.join(lines)
    except (TranscriptUnavailable, Cancelled):
        raise
    except Exception as exc:
        problem = explain(exc)
        if problem.blocked:
            YOUTUBE.block(problem.detail)
        raise problem from None
