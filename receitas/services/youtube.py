"""YouTube Data API: video titles, channels and descriptions."""

from __future__ import annotations

from threading import Event
from typing import Any

from receitas.domain.sanitize import clean, clean_line
from receitas.services.http import ServiceError, request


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
                'fields': 'items(id,snippet(channelTitle,title,description),contentDetails(duration))',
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
