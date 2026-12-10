"""Groq chat completions for ingredient extraction and the audit pass."""

from __future__ import annotations

import json
from typing import Any

from receitas.domain.audit import flagged, lowercase_result, reconcile
from receitas.domain.extraction import SCHEMA, combine, model_lines, validate_selection
from receitas.domain.language import localize_result
from receitas.domain.models import (
    DAILY_FALLBACK,
    DEFAULT_SECOND,
    SECOND_FALLBACK,
    SPEECH_SECOND,
    request_options,
)
from receitas.domain.prompts import (
    AUDIT_PROMPT,
    SECOND_READING,
    SELECTION_RULES,
    SPOKEN_AUDIT,
    SPOKEN_PRIMARY,
)
from receitas.domain.spoken import SCHEMA as SPOKEN_SCHEMA
from receitas.domain.spoken import reconcile_spoken, validate_spoken
from receitas.services.http import Cancelled, ServiceError, carry, request

CHAT_URL = 'https://api.groq.com/openai/v1/chat/completions'
_REASONING_FIELDS = ('reasoning_effort', 'reasoning_format', 'include_reasoning')


def _chat(body: dict[str, Any], settings: dict[str, Any], key: str, second: bool = False) -> Any:
    """Send one chat request. If its model has used up today's allowance, another model reads
    instead (``DAILY_FALLBACK``), so the recipe doesn't wait until tomorrow."""

    def send(payload: dict[str, Any]) -> Any:
        return request(
            'POST',
            CHAT_URL,
            headers={'Authorization': 'Bearer ' + key},
            json=payload,
            cancel=settings.get('_cancel'),
        )

    tried: set[str] = set()
    while True:
        model = body.get('model', '')
        tried.add(model)
        try:
            return send(body)
        except ServiceError as exc:
            other = DAILY_FALLBACK.get(model)
            if exc.kind != 'daily_limit' or not other or other in tried:
                raise
        body = {k: v for k, v in body.items() if k not in _REASONING_FIELDS}
        body.update(model=other, **request_options(other, settings.get('effort', 'balanced'), second))


def select(
    recipe: dict[str, Any], settings: dict[str, Any], key: str, second: bool = False
) -> dict[str, Any]:
    """Ask the model for the ingredient lines of a description, with quotes as evidence."""
    if not recipe['description'].strip():
        return {
            'ingredients': '',
            'evidence': [],
            'status': 'review',
            'note': 'O vídeo não tem descrição. Abra o vídeo e escreva os ingredientes.',
        }
    if not key:
        raise ServiceError('groq_key_missing')
    payload = {
        'receita_alvo': recipe['name'],
        'titulo_video': recipe['video_title'],
        'linhas': model_lines(recipe['description']),
    }
    mandatory = SELECTION_RULES
    system = settings['prompt'] + mandatory
    if second:
        system += SECOND_READING
    body = {
        'model': settings['model'],
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))},
        ],
        'response_format': {
            'type': 'json_schema',
            'json_schema': {'name': 'ingredients', 'strict': True, 'schema': SCHEMA},
        },
        'max_completion_tokens': 8192,
    }
    body.update(request_options(settings['model'], settings.get('effort', 'balanced'), second))
    data = _chat(body, settings, key, second)
    try:
        choice = data['choices'][0]
        if choice.get('finish_reason') != 'stop':
            raise ValueError('incomplete')
        return validate_selection(json.loads(choice['message']['content']), recipe['description'])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError('bad_response', detail='selection reply incomplete') from None


def audit(
    recipe: dict[str, Any], primary: dict[str, Any], settings: dict[str, Any], key: str
) -> dict[str, Any]:
    """A second reading that checks the first one against the description."""
    model = settings.get('cleanup_model', DEFAULT_SECOND)
    if model in _UNAVAILABLE:
        model = SECOND_FALLBACK[model]
    payload = {
        'receita_alvo': recipe['name'],
        'titulo_video': recipe['video_title'],
        'linhas': model_lines(recipe['description']),
        'selecao_preliminar': [{'line': e['line'], 'quote': e['quote']} for e in primary['evidence']],
        'estado_preliminar': primary['status'],
        'tipo_fonte': recipe.get('source_kind', 'description'),
    }
    body = {
        'model': model,
        'messages': [
            {
                'role': 'system',
                'content': AUDIT_PROMPT,
            },
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))},
        ],
        'response_format': {
            'type': 'json_schema',
            'json_schema': {'name': 'audit_ingredients', 'strict': True, 'schema': SCHEMA},
        },
        'max_completion_tokens': 8192,
    }
    data = _second_reading(body, model, settings, key)
    try:
        choice = data['choices'][0]
        if choice.get('finish_reason') != 'stop':
            raise ValueError('incomplete')
        return reconcile(primary, json.loads(choice['message']['content']), recipe['description'])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError('bad_response', detail='audit reply incomplete') from None


# Second-reading models Groq said are gone, during this run of the program.
_UNAVAILABLE: set[str] = set()


def _second_reading(body: dict[str, Any], model: str, settings: dict[str, Any], key: str) -> dict[str, Any]:
    """Ask the second-reading model; if a preview model is gone, use its fallback by itself."""
    body = dict(body, model=model, **request_options(model, settings.get('effort', 'balanced'), False))

    def ask(payload: dict[str, Any]) -> Any:
        return _chat(payload, settings, key)

    try:
        return ask(body)
    except ServiceError as exc:
        fallback = SECOND_FALLBACK.get(model)
        if exc.kind != 'model_unavailable' or not fallback:
            raise
        _UNAVAILABLE.add(model)
        payload = {k: v for k, v in body.items() if k not in _REASONING_FIELDS}
        payload.update(model=fallback, **request_options(fallback, settings.get('effort', 'balanced'), False))
        return ask(payload)


def extract(recipe: dict[str, Any], settings: dict[str, Any], key: str) -> dict[str, Any]:
    """The ingredient list for one recipe, with the second reading the settings ask for."""
    if settings.get('cleanup_pass', False):
        # One extraction + one dependent audit, not three calls per recipe.
        a = select(recipe, settings, key)
        if recipe['description'].strip():
            try:
                a = audit(recipe, a, settings, key)
            except Cancelled:
                raise
            except ServiceError as e:
                a = flagged(
                    dict(a, issues=a.get('issues', []) + ['audit_failed']),
                    'Não deu para fazer a segunda leitura: ' + str(e),
                )
        if settings.get('portuguese_cleanup', True):
            a = localize_result(a)
        return lowercase_result(a)

    double = settings['double_check'] and recipe['description'].strip()
    pool = settings.get('_reading_pool') if settings.get('parallel_checks', True) else None
    if double and pool:
        # The helper threads share this recipe's waiting notice and patience (http.carry).
        first = pool.submit(carry(select), recipe, settings, key)
        second = pool.submit(carry(select), recipe, settings, key, True)
        try:
            a = first.result()
        except Exception:
            second.cancel()
            raise
        try:
            a = combine(a, second.result())
        except Cancelled:
            raise
        except ServiceError as e:
            a['status'] = 'review'
            a['note'] += ' | Não deu para fazer a segunda leitura: ' + str(e)
    else:
        a = select(recipe, settings, key)
        if double:
            try:
                a = combine(a, select(recipe, settings, key, True))
            except Cancelled:
                raise
            except ServiceError as e:
                a['status'] = 'review'
                a['note'] += ' | Não deu para fazer a segunda leitura: ' + str(e)
    if settings.get('portuguese_cleanup', True):
        a = localize_result(a)
    return lowercase_result(a)


# --- ingredients from speech (captions and our transcription) ----------------------


def _spoken_payload(recipe: dict[str, Any], sources: dict[str, Any]) -> dict[str, Any]:
    return {
        'receita_alvo': recipe['name'],
        'titulo_video': recipe.get('video_title', ''),
        **{name: {str(n): text for n, text in lines.items()} for name, lines in sources.items() if lines},
    }


def _spoken_body(model: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        'model': model,
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))},
        ],
        'response_format': {
            'type': 'json_schema',
            'json_schema': {'name': 'spoken_ingredients', 'strict': True, 'schema': SPOKEN_SCHEMA},
        },
        'max_completion_tokens': 4096,
    }


def _content(data: dict[str, Any], what: str) -> dict[str, Any]:
    try:
        choice = data['choices'][0]
        if choice.get('finish_reason') != 'stop':
            raise ValueError('incomplete')
        return json.loads(choice['message']['content'])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError('bad_response', detail=f'{what} reply incomplete') from None


def spoken_select(
    recipe: dict[str, Any], sources: dict[str, Any], settings: dict[str, Any], key: str
) -> dict[str, Any]:
    """First reading of what was said: a candidate list with literal quotes and clean lines."""
    if not key:
        raise ServiceError('groq_key_missing')
    body = _spoken_body(settings['model'], SPOKEN_PRIMARY, _spoken_payload(recipe, sources))
    body.update(request_options(settings['model'], settings.get('effort', 'balanced'), False))
    data = _chat(body, settings, key)
    try:
        return validate_spoken(_content(data, 'spoken selection'), sources)
    except ValueError:
        raise ServiceError('bad_response', detail='spoken selection format') from None


def spoken_audit(
    recipe: dict[str, Any],
    sources: dict[str, Any],
    primary: dict[str, Any],
    settings: dict[str, Any],
    key: str,
) -> dict[str, Any]:
    """Second reading (Qwen by default): checks, completes and cleans the spoken list."""
    model = SPEECH_SECOND  # speech is checked by Qwen, whatever model checks written lists
    if model in _UNAVAILABLE:
        model = SECOND_FALLBACK[model]
    payload = dict(
        _spoken_payload(recipe, sources),
        lista_preliminar=[
            {'fonte': e['source'], 'line': e['line'], 'quote': e['quote'], 'texto': t}
            for e, t in zip(primary['evidence'], primary['ingredients'].splitlines(), strict=False)
        ],
    )
    data = _second_reading(_spoken_body(model, SPOKEN_AUDIT, payload), model, settings, key)
    try:
        return reconcile_spoken(primary, _content(data, 'spoken audit'), sources)
    except ValueError:
        raise ServiceError('bad_response', detail='spoken audit format') from None


# --- names without measures, for {ingredientes_linha} (3.17) -----------------------------------

#: Both are Groq production models and write a short list in about a second. The one with more room
#: in its per-minute allowance is asked first (the 20B one also does the second readings, so on a
#: busy search it is often the fuller one); the other answers when that one can't.
NAMES_MODELS = ('openai/gpt-oss-20b', 'openai/gpt-oss-120b')
NAMES_PATIENCE = 20.0  # seconds of "please wait" accepted before using the names made by rules


def ingredient_names(items: list[str], key: str, cancel: Any = None) -> list[str]:
    """The ingredient names without measures, one per item (raises ServiceError when unreachable).

    Only the ingredient lines are sent. Each model in ``NAMES_MODELS`` is tried in turn; an answer
    that doesn't fit the list is not used.
    """
    from receitas.domain.names import PROMPT as NAMES_PROMPT
    from receitas.domain.names import SCHEMA as NAMES_SCHEMA
    from receitas.domain.names import check_names
    from receitas.services.http import Patience, by_room, current_context, waiting_notice

    if not items:
        return []
    if not key:
        raise ServiceError('groq_key_missing')
    context = current_context()
    notice = context[0] if context and context[0] else (lambda _seconds: None)
    turn = context[2] if context else None
    last: ServiceError = ServiceError('bad_response', detail='names: no model answered')
    for model in by_room(NAMES_MODELS):
        body = {
            'model': model,
            'messages': [
                {'role': 'system', 'content': NAMES_PROMPT},
                {'role': 'user', 'content': json.dumps(items, ensure_ascii=False)},
            ],
            'response_format': {
                'type': 'json_schema',
                'json_schema': {'name': 'nomes', 'strict': True, 'schema': NAMES_SCHEMA},
            },
            'max_completion_tokens': 2048,
            'reasoning_effort': 'low',
            'include_reasoning': False,
            'temperature': 0,
        }
        try:
            with waiting_notice(notice, Patience(NAMES_PATIENCE), turn):
                data = request(
                    'POST',
                    CHAT_URL,
                    headers={'Authorization': 'Bearer ' + key},
                    json=body,
                    cancel=cancel,
                )
            choice = data['choices'][0]
            if choice.get('finish_reason') != 'stop':
                raise ValueError('incomplete')
            names = check_names(items, json.loads(choice['message']['content']))
            if names is None:
                raise ValueError('names do not fit the list')
            return names
        except Cancelled:
            raise
        except ServiceError as exc:
            last = exc
            if exc.kind in ('groq_key_missing', 'groq_key_invalid', 'offline'):
                break  # another model won't help
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            last = ServiceError('bad_response', detail=f'names: {type(exc).__name__}')
    raise last


def fill_inline_names(recipe: dict[str, Any], key: str, cancel: Any = None) -> bool:
    """Save the names for ``{ingredientes_linha}`` on the recipe, if it hasn't got them for this
    exact list. Returns True when the model's names were saved; False keeps the rule-based ones
    (nothing is saved, so a later document can try again). Never raises, except for Pausar."""
    from receitas.domain.names import fingerprint, inline_items, needs_names

    if not needs_names(recipe):
        return False
    items = [item for _, item in inline_items(recipe.get('ingredients', ''))]
    try:
        names = ingredient_names(items, key, cancel)
    except Cancelled:
        raise
    except ServiceError:
        return False
    recipe['inline_names'] = {'for': fingerprint(recipe.get('ingredients', '')), 'names': names}
    return True
