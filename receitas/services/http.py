"""Shared HTTP client with retries, per-model pacing and rate-limit cooldowns, and friendly errors.

Groq's free plan gives each model a small allowance of tokens per minute (8,000 at the time of
writing), and one recipe reading uses about 2,000. Several recipes are read at once, so without
pacing they used the minute's allowance up in seconds and every reader was told to pause, again and
again. Each reply says how much of the allowance is left (``x-ratelimit-remaining-tokens``), so
requests now wait their turn for their own model *before* asking (:func:`_take_turn`), and a
"slow down" answer is rare. Cooldowns and allowances are per model: one busy model never holds up
another, nor YouTube.
"""

from __future__ import annotations

import json
import math
import random
import re
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from threading import Event
from typing import Any

from receitas.errors import AppError
from receitas.system.lazy import requests_attribute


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


def error_message(response: Any) -> str:
    """The service's own explanation of a refusal (empty when there is none)."""
    try:
        error = response.json().get('error')
    except (ValueError, AttributeError):
        return ''
    return str(error.get('message', '')) if isinstance(error, dict) else ''


# Groq's free plan also limits each model per day ("tokens per day (TPD)", "requests per day (RPD)").
# That is not a pause worth waiting for: the reading goes to another model (services.groq).
_DAILY = re.compile(r'per day|\((?:TPD|RPD)\)', re.I)
_daily_until: dict[str, float] = {}
_key_seen: str | None = None  # the allowances belong to a key: another key starts afresh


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


Notice = Callable[[float], object]
#: (told when a service asks us to pause, the recipe's patience, told about waiting for a turn).
Context = tuple[Notice | None, Patience, Notice | None]


@contextmanager
def waiting_notice(
    callback: Notice, patience: Patience | None = None, turn: Notice | None = None
) -> Iterator[None]:
    """While inside, ``callback(seconds)`` is told whenever a service asks us to pause, and all
    such waiting shares one ``Patience``. ``turn(seconds)`` is told when a request waits for its
    turn in the per-minute allowance (a normal, short wait) and ``turn(0)`` when the reading goes
    on after any wait. Helper threads join in through ``carry``."""
    previous = getattr(_local, 'context', None)
    _local.context = (callback, patience or Patience(), turn)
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


def _notify_turn(seconds: float) -> None:
    """Waiting for a turn (``seconds`` > 0), or going on after a wait (0)."""
    context = current_context()
    notice = context[2] if context and len(context) > 2 else None
    if notice is not None:
        try:
            notice(seconds)
        except Exception:
            pass


# --- Groq's per-minute token allowance, per model ------------------------------------------------

MINUTE = 60.0
QUIET_TURN = 2.0  # shorter waits for a turn aren't mentioned on the card
CALM_PAUSE = 15.0  # a shorter "slow down" is shown as waiting for a turn, not as a pause
CHARS_PER_TOKEN = 3.3  # Portuguese text and JSON: about 3.5 characters per token (kept a bit lower)
TYPICAL_REQUEST = 2000  # tokens one reading of a description uses
EXPECTED_ANSWER = 600  # tokens a typical answer (and its short reasoning) uses


@dataclass
class Allowance:
    """One model's tokens per minute as we count them, refilled as time passes."""

    limit: float  # tokens per minute, as Groq said
    left: float
    at: float  # when ``left`` was counted
    pending: float = 0.0  # set aside for requests sent and not answered yet

    def available(self, now: float) -> float:
        """Tokens free right now (the allowance refills evenly over the minute)."""
        return min(self.limit, self.left + max(0.0, now - self.at) * self.limit / MINUTE)


_allowance: dict[str, Allowance] = {}
_first: set[str] = set()  # models whose first request (the one that tells us the allowance) is out
_queues: dict[str, deque[object]] = {}  # requests waiting for a turn, first come first served


def estimate_tokens(body: dict[str, Any]) -> float:
    """About how many tokens a chat request will use from the allowance (question + answer)."""
    try:
        text = json.dumps(body.get('messages', ''), ensure_ascii=False)
    except (TypeError, ValueError):
        text = str(body.get('messages', ''))
    answer = body.get('max_completion_tokens') or EXPECTED_ANSWER
    try:
        answer = min(float(answer), EXPECTED_ANSWER)
    except (TypeError, ValueError):
        answer = EXPECTED_ANSWER
    return len(text) / CHARS_PER_TOKEN + answer


def _note_key(headers: Any) -> None:
    """Forget what we know about the allowances when another key is used (a new key has its own:
    a used-up day on the old one must not stop it)."""
    global _key_seen, _groq_until
    key = headers.get('Authorization') if isinstance(headers, dict) else None
    if not key:
        return
    with _gate_lock:
        if _key_seen is not None and key != _key_seen:
            for known in (_daily_until, _model_until, _allowance, _first):
                known.clear()
            _groq_until = 0.0
        _key_seen = key


def _daily_limit(model: str | None) -> bool:
    """Whether the model's allowance for today is known to be used up (call with the lock held)."""
    return bool(model) and _daily_until.get(str(model), 0.0) > time.monotonic()


def _take_turn(model: str, need: float, cancel: Event | None = None) -> float:
    """Wait until ``model``'s allowance has room for ``need`` tokens, then set them aside.

    Returns the tokens set aside (0 for the first request, whose reply tells us the allowance).
    Until that reply, the other requests for the model wait for it, so the readers of a new search
    don't all ask in the same instant (which used the allowance up and earned everyone a pause).
    Every call must be followed by :func:`_note_allowance`, whatever happens to the request.
    """
    told = False
    ticket = object()
    started = time.monotonic()
    with _gate_lock:
        queue = _queues.setdefault(model, deque())
        queue.append(ticket)
    try:
        while True:
            check_cancel(cancel)
            with _gate_lock:
                if _daily_limit(model):  # found out while this one waited: go to the other model now
                    raise ServiceError('daily_limit', detail=f'{model} daily allowance used up')
                allowance = _allowance.get(model)
                if queue[0] is not ticket:
                    wait = SLICE  # someone asked earlier: they go first, whatever their size
                elif allowance is None:
                    if model not in _first:
                        _first.add(model)
                        need = 0.0
                        break
                    wait = SLICE  # wait for the first reply
                else:
                    now = time.monotonic()
                    free = allowance.available(now)
                    need = min(need, allowance.limit * 0.9)  # a very long question still gets its turn
                    if free >= need:
                        allowance.left, allowance.at = free - need, now
                        allowance.pending += need
                        break
                    wait = (need - free) * MINUTE / allowance.limit
            if not told and max(wait, time.monotonic() - started) >= QUIET_TURN:
                _notify_turn(max(wait, QUIET_TURN))
                told = True
            _sleep(min(max(wait, 0.05), 1.0), cancel)  # never a zero-length spin
    finally:
        with _gate_lock:
            queue.remove(ticket)
    if told:
        _notify_turn(0)
    return need


def by_room(models: Iterable[str], need: float = EXPECTED_ANSWER) -> list[str]:
    """The models that could answer, the one likely to answer soonest first (ties keep the order).

    For small extra requests any model can do: they go where there is room instead of making the
    busier model's line longer.
    """

    def wait(model: str) -> float:
        if _daily_limit(model):
            return math.inf
        allowance = _allowance.get(model)
        if allowance is None:
            return 0.0
        line = len(_queues.get(model, ())) * TYPICAL_REQUEST
        return max(0.0, line + need - allowance.available(time.monotonic())) / max(allowance.limit, 1.0)

    with _gate_lock:
        return sorted(models, key=wait)


def _requested(message: str) -> float | None:
    """The size Groq gave a request it refused ("…Used 5522, Requested 2790."), if it says."""
    found = re.search(r'\bRequested (\d+)', message)
    return float(found.group(1)) if found else None


def _duration(value: Any) -> float | None:
    """Seconds in Groq's reset headers: ``"540ms"``, ``"2.81s"``, ``"1m12s"``, ``"1h2m3.5s"`` or ``"7"``."""
    text = str(value or '').strip().lower()
    if not text:
        return None
    try:
        number = float(text)
        return max(0.0, number) if math.isfinite(number) else None
    except ValueError:
        pass
    parts = _DURATION.fullmatch(text)
    if not parts or not any(parts.groups()):
        return None
    h, m, sec, ms = (float(x) if x else 0.0 for x in parts.groups())
    return h * 3600 + m * 60 + sec + ms / 1000


_DURATION = re.compile(
    r'(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?'
)


def _header_number(headers: Any, name: str) -> float | None:
    try:
        number = float(headers.get(name, ''))
    except (TypeError, ValueError, AttributeError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _used(data: Any) -> float | None:
    """Tokens a reply says it used, if it says."""
    try:
        used = float(data['usage']['total_tokens'])
    except (KeyError, TypeError, ValueError):
        return None
    return used if math.isfinite(used) and used >= 0 else None


def _note_allowance(
    model: str, headers: Any, reserved: float, used: float | None = None, limited: bool = False
) -> None:
    """Learn from a reply how much of ``model``'s allowance is left.

    Groq counts a request when it is done, so its number (``x-ratelimit-remaining-tokens``) minus
    what our requests still on their way have set aside is what is free now. Without a number,
    what was set aside beyond what the reply says it used goes back. A "slow down" without a
    number takes the minute as used up.
    """
    limit = _header_number(headers, 'x-ratelimit-limit-tokens')
    left = _header_number(headers, 'x-ratelimit-remaining-tokens')
    with _gate_lock:
        now = time.monotonic()
        allowance = _allowance.get(model)
        if allowance is None:
            _first.discard(model)  # answered (or failed): the next request may go first
            if limit:
                start = left if left is not None else limit
                _allowance[model] = Allowance(limit=limit, left=min(start, limit), at=now)
            return
        if limit:
            allowance.limit = limit
        allowance.pending = max(0.0, allowance.pending - reserved)
        if left is not None:
            free = left - allowance.pending
        elif limited:
            free = -allowance.pending
        else:
            free = allowance.available(now) + reserved - (used or 0.0)
        allowance.left, allowance.at = max(-allowance.limit, min(allowance.limit, free)), now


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
    told = False
    while True:
        check_cancel(cancel)
        with _gate_lock:
            if _daily_limit(model):
                raise ServiceError('daily_limit', detail=f'{model} daily allowance used up')
            delay = (_model_until.get(model, 0.0) if model else _groq_until) - time.monotonic()
        if delay <= 0:
            break
        if delay > patience.remaining():
            raise ServiceError('busy', detail=f'cooldown {delay:.0f}s')
        if not waited and delay >= QUIET_TURN:
            # A few seconds is just waiting for a turn; only a real pause is called one.
            (_notify_turn if delay < CALM_PAUSE else _notify_wait)(delay)
            told = True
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
    if told:
        _notify_turn(0)  # the card goes back to saying what is happening
    return waited


def _retry_seconds(value: str, default: float) -> float:
    try:
        number = float(value)
        return max(0.0, number) if math.isfinite(number) else default
    except (ValueError, TypeError):
        written = _duration(value)  # "540ms", "1m12s": not standard, but cheap to understand
        if written is not None:
            return written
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
    sent, filled = kwargs.get('json'), kwargs.get('data')
    body: dict[str, Any] = sent if isinstance(sent, dict) else {}
    form: dict[str, Any] = filled if isinstance(filled, dict) else {}
    model = (body.get('model') or form.get('model')) if groq else None  # Whisper sends a form
    if groq and model:
        _note_key(kwargs.get('headers'))
    need = estimate_tokens(body) if groq and model and body else 0.0
    attempt = slowed = 0
    waited = 0.0
    context = current_context()
    patience = context[1] if context else Patience()  # one budget per recipe when reading one
    while True:
        check_cancel(cancel)
        if groq:
            waited += _wait_groq(model, cancel, patience)
        paced = bool(need)  # a Groq chat request: it waits its turn in the model's allowance
        reserved = _take_turn(str(model), need, cancel) if paced else 0.0
        if paced:
            with _gate_lock:
                paused = _model_until.get(str(model), 0.0) > time.monotonic()
            if paused:  # the service asked for a pause while this one waited for its turn
                _note_allowance(str(model), {}, reserved)
                continue
        import requests  # loaded at the first request, not when the window opens

        try:
            r = requests.request(method, url, timeout=(10, 65), **kwargs)
        except BaseException as exc:
            if paced:  # whatever happened, the turn is given back (the next request must not wait forever)
                _note_allowance(str(model), {}, reserved)
            if not isinstance(exc, requests.RequestException):
                raise
            attempt += 1
            if attempt >= 3:
                kind = 'slow' if isinstance(exc, requests.Timeout) else 'offline'
                raise ServiceError(kind, detail=f'{type(exc).__name__} {service}') from None
            _sleep(2 ** (attempt - 1) + random.uniform(0.1, 0.6), cancel)
            continue
        headers = getattr(r, 'headers', {})
        if r.ok:
            try:
                data = r.json()
            except ValueError:
                data = None
            if paced:
                _note_allowance(str(model), headers, reserved, _used(data))
            if data is None:
                raise ServiceError('bad_response', detail=f'invalid body {service}')
            return data
        if paced:
            _note_allowance(str(model), headers, reserved, limited=r.status_code == 429)
        reasons = error_reasons(r)
        if groq and model and r.status_code == 429 and _DAILY.search(error_message(r)):
            # Today's allowance for this model is used up: no one waits minutes for it.
            seconds = _retry_seconds(r.headers.get('Retry-After', ''), 3600.0)
            with _gate_lock:
                _daily_until[str(model)] = time.monotonic() + max(seconds, 60.0)
            raise ServiceError('daily_limit', detail=f'{model} daily allowance used up ({seconds:.0f}s)')
        if _rate_limited(r.status_code, service, reasons):
            if paced:  # Groq counted it bigger than we did: it waits for that much room next time
                need = max(need, _requested(error_message(r)) or 0.0)
            backoff = min(60.0, 2.0 ** (slowed + 1))
            if groq and not r.headers.get('Retry-After'):
                # No Retry-After: Groq's "tokens are back in…" header is the next best answer.
                reset = _duration(r.headers.get('x-ratelimit-reset-tokens'))
                backoff = reset if reset is not None else backoff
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


__getattr__ = requests_attribute  # ``module.requests`` loads the library on first use
