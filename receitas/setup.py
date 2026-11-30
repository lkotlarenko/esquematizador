"""First-run setup: bounded credential probes, shared persistence and optional shortcut."""

import os
import base64
import re
import sys
import subprocess
from pathlib import Path
import requests
from .config import KEY_NAMES

LINKS = {
    'project': 'https://console.cloud.google.com/projectcreate',
    'youtube': 'https://console.cloud.google.com/apis/library/youtube.googleapis.com',
    'credentials': 'https://console.cloud.google.com/apis/credentials',
    'google_help': 'https://developers.google.com/youtube/data/guides/authentication?hl=pt-br',
    'groq': 'https://console.groq.com/keys',
    'groq_help': 'https://console.groq.com/docs/quickstart',
    'drive': 'https://support.google.com/drive/answer/10838124?hl=pt-BR',
}


class SetupError(Exception):
    pass


def normalized_key(value):
    value = value.strip()
    if value and (len(value) > 512 or not re.fullmatch(r'[A-Za-z0-9_.-]+', value)):
        raise SetupError('Cole somente a chave, sem aspas, espaços internos ou o nome da variável.')
    return value


def editorial_name(value):
    """The credit name is optional: when empty, the credit line is left out of documents."""
    value = value.strip()
    if len(value) > 180 or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise SetupError('Digite o nome em uma única linha, com até 180 caracteres.')
    return value


def effective_keys(local):
    """Environment variables win (a developer convenience); the app UI never needs them."""
    return {k: (os.environ.get(k) or local.get(k) or '') for k in KEY_NAMES}


def save_configuration(app, settings, keys):
    """Validate, then write settings and keys in one atomic file. No secrets in exceptions."""
    settings = dict(settings)
    settings['author'] = editorial_name(settings['author'])
    from .document_format import validate_options

    try:
        validate_options(settings)
    except ValueError as exc:
        raise SetupError(str(exc)) from None
    if not settings['output'].strip():
        raise SetupError('Escolha uma pasta para salvar as receitas.')
    if (
        not settings['model'].strip()
        or not settings['cleanup_model'].strip()
        or not settings['prompt'].strip()
        or '$IngredientsList$' not in settings['template']
    ):
        raise SetupError('Confira os modelos, o prompt e o marcador $IngredientsList$.')
    keys = {k: normalized_key(keys.get(k, '')) for k in KEY_NAMES}
    # Environment overrides are not copied into the saved configuration.
    for k in KEY_NAMES:
        if os.environ.get(k):
            keys[k] = app.local_keys.get(k) or ''
    app.store.save(settings, keys)
    app.settings = settings
    app.local_keys = keys
    app.keys = effective_keys(keys)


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


def create_desktop_shortcut():
    if sys.platform != 'win32':
        raise SetupError('A criação automática do atalho está disponível no Windows.')
    archive = Path(sys.argv[0]).resolve()
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    icon = archive.with_name('Receitas.ico')
    if archive.suffix.lower() != '.pyz' or not all(p.is_file() for p in (archive, pythonw, icon)):
        raise SetupError('Arquivos do atalho não encontrados. Extraia o ZIP completo e use Criar atalho.bat.')
    from .windows import APP_ID, SHORTCUT_SCRIPT

    env = dict(
        os.environ,
        RECEITAS_ARCHIVE=str(archive),
        RECEITAS_PYTHONW=str(pythonw),
        RECEITAS_ICON=str(icon),
        RECEITAS_APP_ID=APP_ID,
    )
    try:
        result = subprocess.run(
            [
                'powershell.exe',
                '-NoProfile',
                '-NonInteractive',
                '-EncodedCommand',
                base64.b64encode(SHORTCUT_SCRIPT.encode('utf-16-le')).decode('ascii'),
            ],
            env=env,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise SetupError(
            'Não foi possível criar o atalho. Seus ajustes foram salvos. Use Criar atalho.bat na pasta do aplicativo.'
        ) from None
    if result.returncode == 2:
        raise SetupError(
            'Atalho criado, mas o Windows não aplicou a identidade do ícone na barra de tarefas. O atalho continua funcionando; tente Criar atalho.bat novamente.'
        )
    if result.returncode != 0:
        raise SetupError(
            'Não foi possível criar o atalho. Confira as permissões da Área de Trabalho e use Criar atalho.bat.'
        )
