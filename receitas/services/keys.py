"""Read-only API key checks used by the setup wizard, plus official help links."""

import requests

from receitas.config.store import KEY_NAMES
from receitas.config.validation import SetupError, normalized_key

LINKS = {
    'project': 'https://console.cloud.google.com/projectcreate',
    'youtube': 'https://console.cloud.google.com/apis/library/youtube.googleapis.com',
    'credentials': 'https://console.cloud.google.com/apis/credentials',
    'google_help': 'https://developers.google.com/youtube/data/guides/authentication?hl=pt-br',
    'groq': 'https://console.groq.com/keys',
    'groq_help': 'https://console.groq.com/docs/quickstart',
    'drive': 'https://support.google.com/drive/answer/10838124?hl=pt-BR',
}


def probe_key(kind, key, models=()):
    """One read-only request, no automatic retries or model completions."""
    try:
        key = normalized_key(key)
    except SetupError as exc:
        return False, str(exc)
    if not key:
        return False, 'Cole a chave antes de testar.'
    if kind not in KEY_NAMES:
        return False, 'Serviço desconhecido.'
    google = kind == KEY_NAMES[0]
    url = (
        'https://www.googleapis.com/youtube/v3/videos' if google else 'https://api.groq.com/openai/v1/models'
    )
    headers = {'x-goog-api-key': key} if google else {'Authorization': 'Bearer ' + key}
    # A generic public listing: valid keys get a list back, no specific video involved.
    params = (
        {'part': 'id', 'chart': 'mostPopular', 'maxResults': 1, 'fields': 'items(id)'} if google else None
    )
    try:
        with requests.get(
            url, headers=headers, params=params, timeout=(5, 10), allow_redirects=False
        ) as response:
            status = response.status_code
            if status == 200:
                data = response.json()
                if not isinstance(data, dict):
                    return False, 'Resposta inesperada. Tente novamente.'
                if google:
                    if isinstance(data.get('items'), list):
                        return True, 'YouTube conectado! A consulta de teste funcionou.'
                else:
                    if isinstance(data.get('data'), list):
                        available = {
                            m.get('id')
                            for m in data['data']
                            if isinstance(m, dict) and isinstance(m.get('id'), str) and m.get('active', True)
                        }
                        missing = [m for m in models if m not in available]
                        if missing:
                            return (
                                False,
                                'Chave aceita, mas um modelo selecionado não está disponível. Confira Configurações → IA e revisão.',
                            )
                        return (
                            True,
                            'Groq conectada! Os modelos selecionados estão na lista de modelos disponíveis.',
                        )
                return False, 'Resposta inesperada. Tente novamente.'
            if status == 429:
                return False, 'Limite de consultas atingido. Aguarde e teste novamente.'
            if status in (400, 401, 403):
                if google:
                    return (
                        False,
                        'Acesso recusado. Confira a chave, o projeto selecionado, a ativação da YouTube Data API v3, as restrições e a cota.',
                    )
                return (
                    False,
                    'Acesso recusado. Confira se a chave Groq está correta, ativa e autorizada para o projeto.',
                )
            return False, f'Serviço indisponível (HTTP {status}). Tente novamente mais tarde.'
    except requests.Timeout:
        return False, 'O serviço demorou para responder. Confira a internet e tente novamente.'
    except (requests.RequestException, ValueError):
        return False, 'Não foi possível conectar. Confira a internet e tente novamente.'
