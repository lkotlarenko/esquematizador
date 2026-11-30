"""Validate user input from the wizard and Settings, then persist it."""

import os
import re

from receitas.config.store import KEY_NAMES
from receitas.documents.formatting import validate_options


class SetupError(Exception):
    pass


def normalized_key(value):
    value = value.strip()
    if value and (len(value) > 512 or not re.fullmatch(r'[A-Za-z0-9_.-]+', value)):
        raise SetupError('Cole só a chave, sem aspas e sem espaços no meio.')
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
        raise SetupError(
            'Confira a aba Avançado: as instruções não podem ficar vazias e o modelo precisa do marcador $IngredientsList$.'
        )
    keys = {k: normalized_key(keys.get(k, '')) for k in KEY_NAMES}
    # Environment overrides are not copied into the saved configuration.
    for k in KEY_NAMES:
        if os.environ.get(k):
            keys[k] = app.local_keys.get(k) or ''
    app.store.save(settings, keys)
    app.settings = settings
    app.local_keys = keys
    app.keys = effective_keys(keys)
