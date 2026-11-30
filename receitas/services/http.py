"""Shared HTTP client with retries, per-model rate-limit cooldowns and friendly errors."""

import math
import random
import threading
import time
from email.utils import parsedate_to_datetime

import requests


class ServiceError(Exception):
    """A failure with a message that is safe and friendly to show to the user."""


class Cancelled(ServiceError):
    """The user pressed Pause; the recipe stays as it was and can be resumed."""

    def __init__(self, message='Pausado antes de concluir. Clique no botão principal para continuar.'):
        super().__init__(message)


# Workers share cooldowns by model (legacy callers without a model share the default bucket).
_gate_lock = threading.Lock()
_groq_until = 0.0
_model_until = {}


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def _sleep(seconds, cancel=None):
    """Sleep, but wake up immediately (and stop) when the user pauses."""
    if cancel is None:
        time.sleep(seconds)
    elif cancel.wait(seconds):
        raise Cancelled()


def _wait_groq(model=None, cancel=None):
    while True:
        check_cancel(cancel)
        with _gate_lock:
            delay = (_model_until.get(model, 0.0) if model else _groq_until) - time.monotonic()
        if delay <= 0:
            return
        if delay > 60:
            raise ServiceError('Limite temporário da API. Aguarde antes de tentar novamente.')
        _sleep(min(delay, 1.0), cancel)


def _retry_seconds(value, default):
    try:
        number = float(value)
        return max(0.0, number) if math.isfinite(number) else default
    except (ValueError, TypeError):
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError, AttributeError):
            return default


def request(method, url, cancel=None, **kwargs):
    """Up to three attempts with backoff. ``cancel`` is a threading.Event set by Pause."""
    global _groq_until
    groq = url.startswith('https://api.groq.com/')
    model = (kwargs.get('json') or {}).get('model') if groq else None
    for attempt in range(3):
        check_cancel(cancel)
        if groq:
            _wait_groq(model, cancel)
        try:
            r = requests.request(method, url, timeout=(10, 65), **kwargs)
        except requests.RequestException:
            if attempt == 2:
                raise ServiceError('Sem resposta do serviço. Confira a conexão e tente novamente.') from None
        else:
            if r.ok:
                try:
                    return r.json()
                except ValueError:
                    raise ServiceError('O serviço retornou uma resposta inválida.') from None
            delay = max(2**attempt, _retry_seconds(r.headers.get('Retry-After', ''), 0)) + random.uniform(
                0.1, 0.6
            )
            if r.status_code == 429 and groq:
                # Don't issue another burst during the server's requested cooldown.
                with _gate_lock:
                    until = time.monotonic() + delay
                    if model:
                        _model_until[model] = max(_model_until.get(model, 0.0), until)
                    else:
                        _groq_until = max(_groq_until, until)
            if r.status_code not in (429, 500, 502, 503, 504) or attempt == 2 or delay > 60:
                if r.status_code == 429:
                    raise ServiceError(
                        'Limite temporário da API. Reduza as receitas simultâneas ou tente novamente mais tarde.'
                    )
                service = 'Groq' if groq else 'YouTube' if 'googleapis.com/youtube/' in url else 'Serviço'
                hints = {
                    400: 'Requisição inválida. Confira o modelo selecionado e a compatibilidade com JSON Schema.'
                    if groq
                    else 'Confira os links e a configuração da API.',
                    401: 'Chave de API inválida ou revogada. Atualize-a em Configurações → Avançado.',
                    403: 'Acesso negado ou cota esgotada. Confira as permissões e o painel da API.',
                    404: 'Modelo não disponível nesta conta. Escolha outro modelo em Configurações → IA e revisão.'
                    if groq
                    else 'Recurso não encontrado. Confira o link.',
                    413: 'Descrição muito grande. Abra o vídeo e revise manualmente.',
                }
                raise ServiceError(
                    f'{service} (HTTP {r.status_code}): '
                    + hints.get(r.status_code, 'Serviço indisponível. Tente novamente mais tarde.')
                )
            _sleep(delay, cancel)
            continue
        _sleep(2**attempt + random.uniform(0.1, 0.6), cancel)
