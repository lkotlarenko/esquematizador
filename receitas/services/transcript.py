"""Video captions (public, Brazilian Portuguese only), used when a description has no ingredient list.

Only a track YouTube lists *in Portuguese* is ever read: never an English or Spanish one, and never
one YouTube would machine-translate (those are asked for with ``tlang=`` in their address).
"""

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
#: The tracks that count, best first: Brazilian Portuguese, then Portuguese without a country.
#: European Portuguese ("pt-PT") is left out on purpose: on a Brazilian channel it is a translation.
LANGUAGES = ('pt-BR', 'pt')


def pick_track(tracks: Any) -> Any:
    """The Portuguese captions track to read, or None (pure: tested with simple stand-ins).

    Captions written by the channel come before automatic ones; within each, ``pt-BR`` before
    ``pt``. Anything in another language, or translated by YouTube, is never chosen.
    """
    usable = [
        t
        for t in tracks
        if str(getattr(t, 'language_code', '')) in LANGUAGES
        and 'tlang=' not in str(getattr(t, 'url', '') or '')
    ]

    def rank(track: Any) -> tuple[bool, int]:
        return bool(getattr(track, 'is_generated', False)), LANGUAGES.index(track.language_code)

    return min(usable, key=rank) if usable else None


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
            # Brazilian Portuguese only, never machine-translated (see ``pick_track``).
            track = pick_track(YouTubeTranscriptApi(http_client=session).list(video_id))
            if track is None:
                raise TranscriptUnavailable(NO_CAPTIONS, detail='captions: no pt-BR/pt track')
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
