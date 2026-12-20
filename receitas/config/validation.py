"""Validate user input from the wizard and Settings, then persist it."""

from __future__ import annotations

import os
import re
from typing import Any, Protocol

from receitas.config.store import KEY_NAMES, ConfigStore
from receitas.documents.formatting import validate_options


class SetupError(Exception):
    """A setting the person must fix before saving; the message is shown as is."""


class ConfigOwner(Protocol):
    """What ``save_configuration`` updates: the main window (``App``) in practice."""

    store: ConfigStore
    settings: dict[str, Any]
    local_keys: dict[str, str]
    keys: dict[str, str]


def normalized_key(value: str) -> str:
    """An access code (API key) as pasted, trimmed; raises SetupError when it can't be one (quotes, spaces…)."""
    value = value.strip()
    if value and (len(value) > 512 or not re.fullmatch(r'[A-Za-z0-9_.-]+', value)):
        raise SetupError('Cole só o código, sem aspas e sem espaços no meio.')
    return value


NAME_REQUIRED = (
    'Escreva o seu nome para continuar. Ele aparece no final de cada receita, como quem a escreveu '
    '("Receita escrita por…"), e o primeiro nome aparece na saudação da tela inicial.'
)


def editorial_name(value: str) -> str:
    """The name as typed, tidied; raises SetupError when it isn't a single, reasonable line."""
    value = value.strip()
    if len(value) > 180 or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise SetupError('Digite o nome em uma única linha, com até 180 caracteres.')
    return value


def required_name(value: str) -> str:
    """Her name, which is never empty: it signs every recipe and greets her on the home screen."""
    value = editorial_name(value)
    if not value:
        raise SetupError(NAME_REQUIRED)
    return value


def effective_keys(local: dict[str, Any]) -> dict[str, Any]:
    """Environment variables win (a developer convenience); the app UI never needs them."""
    return {k: (os.environ.get(k) or local.get(k) or '') for k in KEY_NAMES}


def save_configuration(app: ConfigOwner, settings: dict[str, Any], keys: dict[str, Any]) -> None:
    """Validate, then write settings and keys in one atomic file. No secrets in exceptions."""
    settings = dict(settings)
    settings['author'] = required_name(settings['author'])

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
    ):
        raise SetupError('Confira a aba Avançado: as instruções da leitura não podem ficar vazias.')
    keys = {k: normalized_key(keys.get(k, '')) for k in KEY_NAMES}
    # Environment overrides are not copied into the saved configuration.
    for k in KEY_NAMES:
        if os.environ.get(k):
            keys[k] = app.local_keys.get(k) or ''
    app.store.save(settings, keys)
    app.settings = settings
    app.local_keys = keys
    app.keys = effective_keys(keys)
