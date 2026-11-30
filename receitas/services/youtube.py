"""YouTube Data API: video titles, channels and descriptions."""

from receitas.services.http import ServiceError, request


def youtube(ids, key, cancel=None):
    if not key:
        raise ServiceError('Configure a chave da API do YouTube.')
    result = {}
    for start in range(0, len(ids), 50):
        data = request(
            'GET',
            'https://www.googleapis.com/youtube/v3/videos',
            cancel=cancel,
            params={
                'id': ','.join(ids[start : start + 50]),
                'key': key,
                'part': 'snippet',
                'fields': 'items(id,snippet(channelTitle,title,description))',
            },
        )
        if not isinstance(data, dict) or not isinstance(data.get('items'), list):
            raise ServiceError('YouTube retornou dados inválidos. Tente novamente.')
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
            result[x['id']] = snippet
    return result
