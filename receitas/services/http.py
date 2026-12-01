"""Shared HTTP client with retries, per-model rate-limit cooldowns and friendly errors."""

from __future__ import annotations

import math
import random
import threading
import time
from collections.abc import Iterable
from email.utils import parsedate_to_datetime
from threading import Event
from typing import Any

import requests

from receitas.errors import AppError


class ServiceError(AppError):
    """A network/service failure. ``str()`` is a friendly one-liner; ``kind`` picks the full explanation."""


class Cancelled(ServiceError):
    """The user pressed Pause; the recipe stays as it was and can be resumed."""

    def __init__(self) -> None:
        super().__init__('cancelled')


def _service(url: str) -> str:
    if url.startswith('https://api.groq.com/'):
        return 'groq'
    if 'googleapis.com/youtube/' in url:
        return 'youtube'
    return 'other'


# Reasons in the services' error bodies that change the explanation for the same status.
_YOUTUBE_QUOTA = {'quotaExceeded', 'dailyLimitExceeded', 'rateLimitExceeded', 'userRateLimitExceeded'}
_GROQ_CODES = {
    'json_validate_failed': 'bad_response',  # the reply did not fit the format; trying again helps
    'context_length_exceeded': 'too_large',
    'model_not_found': 'model_unavailable',
    'model_decommissioned': 'model_unavailable',
    'invalid_api_key': 'groq_key_invalid',
}


def error_reasons(response: Any) -> set[str]:
    """The machine-readable reasons a service gave for refusing (empty when there are none)."""
    try:
        error = response.json().get('error')
    except (ValueError, AttributeError):
        return set()
    if not isinstance(error, dict):
        return set()
    reasons = {str(error.get(k)) for k in ('code', 'status', 'type') if error.get(k)}
    for item in error.get('errors') or []:
        if isinstance(item, dict) and item.get('reason'):
            reasons.add(str(item['reason']))
    details = error.get('details')
    for item in details if isinstance(details, list) else []:
        if isinstance(item, dict) and item.get('reason'):
            reasons.add(str(item['reason']))
    return reasons


def _kind_for_status(status: int, service: str, given: Iterable[str] = ()) -> str:
    """Map a refusal from a service to the explanation the person will see."""
    reasons = set(given)
    if service == 'youtube' and status == 403:
        # Only a used-up quota resets tomorrow. A key limited to websites, or a project with the
        # YouTube API turned off, also answers 403 and needs a new or adjusted key instead.
        return 'quota' if not reasons or reasons & _YOUTUBE_QUOTA else 'youtube_key_invalid'
    if service == 'groq' and status in (400, 404, 413):
        for code in reasons:
            if code in _GROQ_CODES:
                return _GROQ_CODES[code]
    if status == 429:
        return 'busy'
    if status >= 500:
        return 'service_down'
    if status == 413:
        return 'too_large'
    if service == 'youtube':
        # YouTube answers 400 for a malformed/unknown key and 403 for quota or a disabled API.
        return {
            400: 'youtube_key_invalid',
            401: 'youtube_key_invalid',
            403: 'quota',
            404: 'video_unavailable',
        }.get(status, 'unexpected')
    if service == 'groq':
        return {
            400: 'model_unavailable',
            401: 'groq_key_invalid',
            403: 'groq_key_invalid',
            404: 'model_unavailable',
        }.get(status, 'unexpected')
    return 'unexpected'


# Workers share cooldowns by model (legacy callers without a model share the default bucket).
_gate_lock = threading.Lock()
_groq_until = 0.0
_model_until: dict[str, float] = {}


def check_cancel(cancel: Event | None) -> None:
    """Stop right here (raise Cancelled) when the person pressed Pausar."""
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def _sleep(seconds: float, cancel: Event | None = None) -> None:
    """Sleep, but wake up immediately (and stop) when the user pauses."""
    if cancel is None:
        time.sleep(seconds)
    elif cancel.wait(seconds):
        raise Cancelled()


def _wait_groq(model: str | None = None, cancel: Event | None = None) -> None:
    while True:
        check_cancel(cancel)
        with _gate_lock:
            delay = (_model_until.get(model, 0.0) if model else _groq_until) - time.monotonic()
        if delay <= 0:
            return
        if delay > 60:
            raise ServiceError('busy', detail=f'cooldown {delay:.0f}s')
        _sleep(min(delay, 1.0), cancel)


def _retry_seconds(value: str, default: float) -> float:
    try:
        number = float(value)
        return max(0.0, number) if math.isfinite(number) else default
    except (ValueError, TypeError):
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError, AttributeError):
            return default


def request(method: str, url: str, cancel: Event | None = None, **kwargs: Any) -> Any:
    """Up to three attempts with backoff. ``cancel`` is a threading.Event set by Pause."""
    global _groq_until
    service = _service(url)
    groq = service == 'groq'
    model = (kwargs.get('json') or {}).get('model') if groq else None
    for attempt in range(3):
        check_cancel(cancel)
        if groq:
            _wait_groq(model, cancel)
        try:
            r = requests.request(method, url, timeout=(10, 65), **kwargs)
        except requests.RequestException as exc:
            if attempt == 2:
                kind = 'slow' if isinstance(exc, requests.Timeout) else 'offline'
                raise ServiceError(kind, detail=f'{type(exc).__name__} {service}') from None
        else:
            if r.ok:
                try:
                    return r.json()
                except ValueError:
                    raise ServiceError('bad_response', detail=f'invalid body {service}') from None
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
                reasons = error_reasons(r)
                raise ServiceError(
                    _kind_for_status(r.status_code, service, reasons),
                    detail=f'status {r.status_code} {service} ' + ','.join(sorted(reasons))[:120],
                )
            _sleep(delay, cancel)
            continue
        _sleep(2**attempt + random.uniform(0.1, 0.6), cancel)
    raise AssertionError('not reached: the last attempt always returns or raises')
