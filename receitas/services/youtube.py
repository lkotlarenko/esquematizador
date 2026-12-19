"""YouTube Data API: video titles, channels, descriptions and the channel's own comments.

Everything here uses the official API with her YouTube key (read-only, public data): it never
meets YouTube's robot checks, unlike captions and audio (see ``services/pace.py``).
"""

from __future__ import annotations

from threading import Event
from typing import Any

from receitas.domain.sanitize import clean, clean_line
from receitas.services.http import Cancelled, ServiceError, request


def youtube(ids: list[str], key: str, cancel: Event | None = None) -> dict[Any, Any]:
    """Title, channel, description and length of each video, by id (missing ones are left out)."""
    if not key:
        raise ServiceError('youtube_key_missing')
    result = {}
    for start in range(0, len(ids), 50):
        data = request(
            'GET',
            'https://www.googleapis.com/youtube/v3/videos',
            cancel=cancel,
            params={
                'id': ','.join(ids[start : start + 50]),
                'key': key,
                'part': 'snippet,contentDetails',  # one request, same quota; the length decides about listening
                'fields': 'items(id,snippet(channelId,channelTitle,title,description),contentDetails(duration))',
            },
        )
        if not isinstance(data, dict) or not isinstance(data.get('items'), list):
            raise ServiceError('bad_response', detail='unexpected youtube payload')
        for x in data['items']:
            if (
                not isinstance(x, dict)
                or not isinstance(x.get('id'), str)
                or not isinstance(x.get('snippet'), dict)
            ):
                continue
            snippet = x['snippet']
            if any(not isinstance(snippet.get(k, ''), str) for k in ('channelTitle', 'title', 'description')):
                continue
            # Hidden characters out at the door, so every later step (and the document) sees clean text.
            snippet = dict(
                snippet,
                title=clean_line(snippet.get('title', '')),
                channelTitle=clean_line(snippet.get('channelTitle', '')),
                description=clean(snippet.get('description', '')),
            )
            details = x.get('contentDetails')
            duration = details.get('duration', '') if isinstance(details, dict) else ''
            result[x['id']] = dict(snippet, duration=duration if isinstance(duration, str) else '')
    return result


COMMENTS_URL = 'https://www.googleapis.com/youtube/v3/commentThreads'
MAX_COMMENT_CHARS = 8000  # a list of ingredients fits many times over


def author_comments(
    video_id: str, channel_id: str, key: str, cancel: Event | None = None, detail: list[str] | None = None
) -> str:
    """What the video's own channel wrote in its comments (often the pinned list of ingredients).

    One request (1 unit of the daily quota) for the most relevant comments, where a pinned one
    comes first; only the channel's own comments are kept, never anyone else's. Returns '' when
    there are none, when comments are turned off, or on any problem: this is only an extra place
    to look, so it never stops the recipe. ``detail`` collects a short reason for "Copiar detalhes".
    """
    if not (video_id and channel_id and key):
        return ''
    try:
        data = request(
            'GET',
            COMMENTS_URL,
            cancel=cancel,
            params={
                'part': 'snippet',
                'videoId': video_id,
                'maxResults': 50,
                'order': 'relevance',
                'textFormat': 'plainText',
                'key': key,
                'fields': 'items(snippet(topLevelComment(snippet(authorChannelId,textOriginal))))',
            },
        )
    except Cancelled:
        raise
    except ServiceError as exc:
        if detail is not None:
            detail.append(f'comments: {exc.kind} ({exc.detail[:80]})')
        return ''
    texts: list[str] = []
    for item in data.get('items', []) if isinstance(data, dict) else []:
        try:
            comment = item['snippet']['topLevelComment']['snippet']
            author = comment.get('authorChannelId', {}).get('value', '')
            text = comment.get('textOriginal', '')
        except (KeyError, TypeError, AttributeError):
            continue
        if author == channel_id and isinstance(text, str) and clean(text).strip():
            texts.append(clean(text).strip())
    texts.sort(key=len, reverse=True)  # the long one is the list; "obrigada!" replies come last
    joined = '\n\n'.join(texts)
    return joined[:MAX_COMMENT_CHARS]
