"""Read-only checks of the free access codes (used by the welcome guide), plus official help links."""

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


def probe_key(kind: str, key: str, models: list[str] | tuple[()] = ()) -> tuple[bool, str]:
    """One read-only request, no automatic retries or model completions."""
    try:
        key = normalized_key(key)
    except SetupError as exc:
        return False, str(exc)
    if not key:
        return False, 'Cole o código antes de testar.'
    if kind not in KEY_NAMES:
        return False, 'Serviço desconhecido.'
    google = kind == KEY_NAMES[0]
    url = (
        'https://www.googleapis.com/youtube/v3/videos' if google else 'https://api.groq.com/openai/v1/models'
    )
    headers = {'x-goog-api-key': key} if google else {'Authorization': 'Bearer ' + key}
    # A generic public listing: valid keys get a list back, no specific video involved.
    params: dict[str, str | int] | None = (
        {'part': 'id', 'chart': 'mostPopular', 'maxResults': 1, 'fields': 'items(id)'} if google else None
    )
    import requests  # loaded when a key is tested, not when the window opens

    try:
        with requests.get(
            url, headers=headers, params=params, timeout=(5, 10), allow_redirects=False
        ) as response:
            status = response.status_code
            if status == 200:
                data = response.json()
                if not isinstance(data, dict):
                    return False, 'O teste não deu certo agora. Tente de novo em instantes.'
                if google:
                    if isinstance(data.get('items'), list):
                        return True, 'Tudo certo! Código funcionando ✓'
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
                                'O código funciona, mas a inteligência artificial escolhida não está disponível. Em Configurações → Inteligência artificial, escolha a recomendada.',
                            )
                        return (
                            True,
                            'Tudo certo! Código funcionando ✓',
                        )
                return False, 'O teste não deu certo agora. Tente de novo em instantes.'
            if status == 429:
                return False, 'O serviço pediu uma pausa. Espere um minutinho e teste de novo.'
            if status in (400, 401, 403):
                if google:
                    return (
                        False,
                        'O YouTube não aceitou este código. Confira se copiou o código inteiro e se ligou o YouTube no mesmo projeto (passo 2).',
                    )
                return (
                    False,
                    'A Groq não aceitou este código. Confira se copiou o código inteiro: o jeito mais fácil é usar o botão de copiar ao lado dele no site.',
                )
            return False, 'O serviço está fora do ar agora. Tente de novo mais tarde.'
    except requests.Timeout:
        return False, 'O serviço demorou para responder. Confira a internet e teste de novo.'
    except (requests.RequestException, ValueError):
        return False, 'Não consegui me conectar. Confira a internet e teste de novo.'
