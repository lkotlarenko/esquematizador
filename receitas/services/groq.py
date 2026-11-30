"""Groq chat completions for ingredient extraction and the audit pass."""

import json

from receitas.domain.audit import flagged, lowercase_result, reconcile, shuffle_result
from receitas.domain.extraction import SCHEMA, combine, source_lines, validate_selection
from receitas.domain.language import localize_result
from receitas.domain.models import DEFAULT_SECOND, SECOND_FALLBACK, request_options
from receitas.domain.prompts import AUDIT_PROMPT, AUDIT_TRANSCRIPT_RULE, SECOND_READING, SELECTION_RULES
from receitas.services.http import Cancelled, ServiceError, request


def select(recipe, settings, key, second=False):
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
        'linhas': source_lines(recipe['description']),
    }
    mandatory = SELECTION_RULES
    system = settings['prompt'] + mandatory
    if second:
        system += SECOND_READING
    body = {
        'model': settings['model'],
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)},
        ],
        'response_format': {
            'type': 'json_schema',
            'json_schema': {'name': 'ingredients', 'strict': True, 'schema': SCHEMA},
        },
        'max_completion_tokens': 8192,
    }
    body.update(request_options(settings['model'], settings.get('effort', 'balanced'), second))
    data = request(
        'POST',
        'https://api.groq.com/openai/v1/chat/completions',
        headers={'Authorization': 'Bearer ' + key},
        json=body,
        cancel=settings.get('_cancel'),
    )
    try:
        choice = data['choices'][0]
        if choice.get('finish_reason') != 'stop':
            raise ValueError('incomplete')
        return validate_selection(json.loads(choice['message']['content']), recipe['description'])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError('bad_response', detail='selection reply incomplete') from None


def audit(recipe, primary, settings, key):
    model = settings.get('cleanup_model', DEFAULT_SECOND)
    if model in _UNAVAILABLE:
        model = SECOND_FALLBACK[model]
    payload = {
        'receita_alvo': recipe['name'],
        'titulo_video': recipe['video_title'],
        'linhas': source_lines(recipe['description']),
        'selecao_preliminar': [{'line': e['line'], 'quote': e['quote']} for e in primary['evidence']],
        'estado_preliminar': primary['status'],
        'tipo_fonte': recipe.get('source_kind', 'description'),
    }
    body = {
        'model': model,
        'messages': [
            {
                'role': 'system',
                'content': AUDIT_PROMPT
                + (AUDIT_TRANSCRIPT_RULE if recipe.get('source_kind') == 'transcript' else ''),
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
_UNAVAILABLE = set()


def _second_reading(body, model, settings, key):
    """Ask the second-reading model; if a preview model is gone, use its fallback by itself."""
    body = dict(body, model=model, **request_options(model, settings.get('effort', 'balanced'), False))

    def ask(payload):
        return request(
            'POST',
            'https://api.groq.com/openai/v1/chat/completions',
            headers={'Authorization': 'Bearer ' + key},
            json=payload,
            cancel=settings.get('_cancel'),
        )

    try:
        return ask(body)
    except ServiceError as exc:
        fallback = SECOND_FALLBACK.get(model)
        if exc.kind != 'model_unavailable' or not fallback:
            raise
        _UNAVAILABLE.add(model)
        payload = {k: v for k, v in body.items() if k not in ('reasoning_effort', 'reasoning_format')}
        payload.update(model=fallback, **request_options(fallback, settings.get('effort', 'balanced'), False))
        return ask(payload)


def extract(recipe, settings, key):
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
        a = lowercase_result(a)
        if settings.get('shuffle_ingredients', True):
            a = shuffle_result(a, description=recipe['description'])
        return a

    double = settings['double_check'] and recipe['description'].strip()
    pool = settings.get('_reading_pool') if settings.get('parallel_checks', True) else None
    if double and pool:
        first = pool.submit(select, recipe, settings, key)
        second = pool.submit(select, recipe, settings, key, True)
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
    a = lowercase_result(a)
    if settings.get('shuffle_ingredients', False):
        a = shuffle_result(a, description=recipe['description'])
    return a
