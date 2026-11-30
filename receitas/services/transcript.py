"""Video captions (public, Portuguese only), used when a description has no ingredient list."""

import requests

from receitas.domain.parsing import ID_RE


class TranscriptUnavailable(Exception):
    def __init__(self, message, blocked=False):
        super().__init__(message)
        self.blocked = blocked  # YouTube is refusing this computer, not missing captions


BLOCKED = (
    'O YouTube bloqueou por um tempo a leitura das legendas neste computador. '
    'Abra o vídeo e confira os ingredientes.'
)


class TimedSession(requests.Session):
    def request(self, method, url, **kwargs):
        kwargs.setdefault('timeout', (8, 15))
        return super().request(method, url, **kwargs)


def fetch_transcript(video_id):
    if not ID_RE.fullmatch(video_id):
        raise TranscriptUnavailable('O link do vídeo parece incompleto.')
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        raise TranscriptUnavailable(
            'A leitura das legendas não está disponível nesta instalação. Instale a versão mais recente do programa.'
        ) from None
    try:
        with TimedSession() as session:
            # Prefer Brazilian/Portuguese captions. Do not machine-translate the evidence.
            tracks = YouTubeTranscriptApi(http_client=session).list(video_id)
            track = tracks.find_transcript(['pt-BR', 'pt', 'pt-PT'])
            captions = track.fetch()
            lines = []
            part = []
            count = 0
            for caption in captions:
                text = ' '.join(caption.text.split())
                if not text:
                    continue
                # Only remove exact consecutive duplicates, not repeated ingredients elsewhere.
                if part and part[-1] == text:
                    continue
                part.append(text)
                count += len(text) + 1
                if count > 42000:
                    raise TranscriptUnavailable('As legendas deste vídeo são longas demais. Confira o vídeo.')
                if len(part) >= 4 or text.endswith(('.', '?', '!')):
                    lines.append(' '.join(part))
                    part = []
            if part:
                lines.append(' '.join(part))
        if not lines:
            raise TranscriptUnavailable('As legendas deste vídeo estão vazias. Confira o vídeo.')
        return '\n'.join(lines)
    except TranscriptUnavailable:
        raise
    except Exception as exc:
        if type(exc).__name__ in ('RequestBlocked', 'IpBlocked', 'TooManyRequests'):
            raise TranscriptUnavailable(BLOCKED, blocked=True) from None
        raise TranscriptUnavailable(
            'Este vídeo não tem legendas em português. Abra o vídeo e confira os ingredientes.'
        ) from None
