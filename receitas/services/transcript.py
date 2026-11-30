"""Optional public-caption fallback; no invented speech, audio downloads or extra keys."""

import requests

from receitas.domain.parsing import ID_RE
from receitas.domain.prompts import TRANSCRIPT_RULES
from receitas.services.http import Cancelled, ServiceError


class TranscriptUnavailable(Exception):
    pass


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
    except Exception:
        raise TranscriptUnavailable(
            'Este vídeo não tem legendas em português. Abra o vídeo e confira os ingredientes.'
        ) from None


def fallback(recipe, initial, settings, key, extractor):
    if initial.get('ingredients', '').strip() or not settings.get('transcript_fallback', True) or not key:
        return initial
    try:
        text = fetch_transcript(recipe['id'])
    except TranscriptUnavailable as exc:
        return dict(
            initial,
            status='review',
            issues=initial.get('issues', []) + ['transcript_unavailable'],
            note=' | '.join(filter(None, [initial.get('note', ''), str(exc)])),
        )
    local = dict(recipe, description=text, source_kind='transcript')
    cfg = dict(
        settings,
        prompt=settings['prompt'] + TRANSCRIPT_RULES,
    )

    try:
        result = extractor(local, cfg, key)
    except Cancelled:
        raise
    except ServiceError as exc:
        return dict(
            initial,
            status='review',
            issues=initial.get('issues', []) + ['transcript_unavailable'],
            note=' | '.join(
                filter(None, [initial.get('note', ''), 'Busca na transcrição falhou: ' + str(exc)])
            ),
        )
    return dict(
        result,
        status='review',
        source_kind='transcript',
        transcript=text,
        issues=result.get('issues', []) + ['transcript'],
        note=' | '.join(
            filter(
                None,
                [
                    'Lista obtida da transcrição do vídeo. Confira todos os ingredientes e quantidades; a legenda pode conter erros.',
                    result.get('note', ''),
                ],
            )
        ),
    )
