"""Shared HTTP client with retries, per-model rate-limit cooldowns and friendly errors."""

from __future__ import annotations

import math
import random
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
from threading import Event
from typing import Any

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


# A service that asks us to slow down is waited for, then asked again, for up to this long in
# total per recipe (a recipe is never skipped for a temporary pause). Beyond that, or when the
# service asks for a wait longer than this (e.g. a daily limit), the recipe shows "busy".
RATE_LIMIT_PATIENCE = 9 * 60.0
SLICE = 0.2  # seconds between checks of Pausar/close while waiting
STAGGER = 1.5  # after a shared pause, each worker waits a little extra so they don't all ask at once
_local = threading.local()


class Patience:
    """How much waiting is left for one recipe, shared by every request made while reading it
    (first reading, second reading, captions, audio), even from helper threads."""

    def __init__(self, seconds: float = RATE_LIMIT_PATIENCE) -> None:
        self.left = seconds
        self.lock = threading.Lock()

    def remaining(self) -> float:
        """Seconds of waiting still allowed."""
        with self.lock:
            return self.left

    def spend(self, seconds: float) -> None:
        """Count time spent waiting."""
        with self.lock:
            self.left = max(0.0, self.left - seconds)


Context = tuple[Callable[[float], object] | None, Patience]


@contextmanager
def waiting_notice(callback: Callable[[float], object], patience: Patience | None = None) -> Iterator[None]:
    """While inside, ``callback(seconds)`` is told whenever a service makes us wait, and all
    waiting shares one ``Patience``. Helper threads join in through ``carry``."""
    previous = getattr(_local, 'context', None)
    _local.context = (callback, patience or Patience())
    try:
        yield
    finally:
        _local.context = previous


def current_context() -> Context | None:
    """The waiting notice and patience of the recipe being read on this thread, if any."""
    return getattr(_local, 'context', None)


def carry(fn: Callable[..., Any]) -> Callable[..., Any]:
    """``fn`` wrapped to run with this thread's notice and patience (for a helper thread)."""
    context = current_context()

    def run(*args: Any, **kwargs: Any) -> Any:
        previous = getattr(_local, 'context', None)
        _local.context = context
        try:
            return fn(*args, **kwargs)
        finally:
            _local.context = previous

    return run


def _notify_wait(seconds: float) -> None:
    context = current_context()
    notice = context[0] if context else None
    if notice is not None and seconds >= 1:
        try:
            notice(seconds)
        except Exception:  # a closed window must not break the reading
            pass


def _sleep(seconds: float, cancel: Event | None = None) -> None:
    """Sleep in short slices, waking up at once (and stopping) when the user pauses or closes."""
    end = time.monotonic() + max(0.0, seconds)
    while True:
        check_cancel(cancel)
        left = end - time.monotonic()
        if left <= 0:
            return
        if cancel is None:
            time.sleep(min(SLICE, left))
        elif cancel.wait(min(SLICE, left)):
            raise Cancelled()


def _wait_groq(
    model: str | None = None, cancel: Event | None = None, patience: Patience | None = None
) -> float:
    """Wait out a cooldown Groq asked for (shared by all workers); returns how long it waited.

    When the pause ends, each worker waits a small random extra moment, so they don't all ask
    again in the same instant (which tends to earn another pause).
    """
    patience = patience or Patience()
    waited = 0.0
    while True:
        check_cancel(cancel)
        with _gate_lock:
            delay = (_model_until.get(model, 0.0) if model else _groq_until) - time.monotonic()
        if delay <= 0:
            break
        if delay > patience.remaining():
            raise ServiceError('busy', detail=f'cooldown {delay:.0f}s')
        if not waited:
            _notify_wait(delay)
        step = min(delay, 1.0)
        _sleep(step, cancel)
        patience.spend(step)
        waited += step
    if waited:
        extra = min(random.uniform(0, STAGGER), patience.remaining())
        if extra > 0:
            _sleep(extra, cancel)
            patience.spend(extra)
            waited += extra
    return waited


def _retry_seconds(value: str, default: float) -> float:
    try:
        number = float(value)
        return max(0.0, number) if math.isfinite(number) else default
    except (ValueError, TypeError):
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError, AttributeError):
            return default


def _rate_limited(status: int, service: str, reasons: set[str]) -> bool:
    """A temporary "slow down" (worth waiting for), not a used-up daily quota or a refusal."""
    if status == 429:
        return not (reasons & {'quotaExceeded', 'dailyLimitExceeded'})
    if service == 'youtube' and status == 403:
        return bool(reasons & {'rateLimitExceeded', 'userRateLimitExceeded'})
    return service == 'groq' and status == 503


def request(method: str, url: str, cancel: Event | None = None, **kwargs: Any) -> Any:
    """Ask a service, retrying what is temporary. ``cancel`` is the threading.Event set by Pause.

    Lost connections and server hiccups get three attempts with backoff. A request to slow down
    (rate limit) is waited out, honouring Retry-After (else 2, 4, 8… up to 60 s), and asked again
    until it works, for up to ``RATE_LIMIT_PATIENCE`` in total; the wait can be paused at any moment.
    """
    global _groq_until
    service = _service(url)
    groq = service == 'groq'
    model = (kwargs.get('json') or {}).get('model') if groq else None
    attempt = slowed = 0
    waited = 0.0
    context = current_context()
    patience = context[1] if context else Patience()  # one budget per recipe when reading one
    while True:
        check_cancel(cancel)
        if groq:
            waited += _wait_groq(model, cancel, patience)
        import requests  # loaded at the first request, not when the window opens

        try:
            r = requests.request(method, url, timeout=(10, 65), **kwargs)
        except requests.RequestException as exc:
            attempt += 1
            if attempt >= 3:
                kind = 'slow' if isinstance(exc, requests.Timeout) else 'offline'
                raise ServiceError(kind, detail=f'{type(exc).__name__} {service}') from None
            _sleep(2 ** (attempt - 1) + random.uniform(0.1, 0.6), cancel)
            continue
        if r.ok:
            try:
                return r.json()
            except ValueError:
                raise ServiceError('bad_response', detail=f'invalid body {service}') from None
        reasons = error_reasons(r)
        if _rate_limited(r.status_code, service, reasons):
            backoff = min(60.0, 2.0 ** (slowed + 1))
            delay = max(_retry_seconds(r.headers.get('Retry-After', ''), backoff), 1.0) + random.uniform(
                0.1, 0.6
            )
            if groq:
                # Every worker waits out the same cooldown instead of trying again in a burst.
                with _gate_lock:
                    until = time.monotonic() + delay
                    if model:
                        _model_until[model] = max(_model_until.get(model, 0.0), until)
                    else:
                        _groq_until = max(_groq_until, until)
            if delay <= patience.remaining():
                if groq:
                    waited += _wait_groq(model, cancel, patience)
                else:
                    _notify_wait(delay)
                    _sleep(delay, cancel)
                    patience.spend(delay)
                    waited += delay
                slowed += 1
                continue
            raise ServiceError('busy', detail=f'status {r.status_code} {service} waited {waited:.0f}s')
        if r.status_code in (500, 502, 503, 504) and attempt < 2:
            attempt += 1
            delay = max(2**attempt, _retry_seconds(r.headers.get('Retry-After', ''), 0)) + random.uniform(
                0.1, 0.6
            )
            if delay <= 60:
                _sleep(delay, cancel)
                continue
        raise ServiceError(
            _kind_for_status(r.status_code, service, reasons),
            detail=f'status {r.status_code} {service} ' + ','.join(sorted(reasons))[:120],
        )


def __getattr__(name: str) -> Any:
    """``module.requests`` still works (tests reach it so); the library itself loads lazily."""
    if name == 'requests':
        import requests

        return requests
    raise AttributeError(name)
