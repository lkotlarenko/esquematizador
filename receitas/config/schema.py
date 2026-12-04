"""Validate and migrate settings loaded from disk."""

from __future__ import annotations

from typing import Any

from receitas.config.defaults import DEFAULTS
from receitas.documents.formatting import LEGACY_FORMATTING_KEYS, migrate_settings
from receitas.domain.prompts import OLD_PROMPTS

REQUIRED_TEXT = ('output', 'model', 'cleanup_model', 'prompt')
CHOICES = {
    'theme': ('auto', 'light', 'dark'),
    'drive_mode': ('off', 'sync', 'api'),
    'effort': ('balanced', 'fast', 'careful'),
}
BOUNDS = {'workers': (1, 6), 'font_size': (10, 20)}


def clean_settings(
    data: dict[str, Any], legacy: bool = False, problems: list[str] | None = None
) -> dict[str, Any]:
    """Validate settings and migrate older formats without hardcoding anyone's details.

    A value with the wrong type, an unknown option or a missing required text falls
    back to its default on its own; the names of those settings are appended to
    ``problems`` so the app can tell the user. Everything else is kept.

    ``legacy`` marks data from the pre-3.0 ``settings.json``. Those files stored only
    values the user changed, so missing promo text falls back to the phrase that was
    the default back then, keeping existing documents identical.
    """
    if not isinstance(data, dict):
        raise ValueError('Configuração inválida')
    problems = [] if problems is None else problems

    data = migrate_settings(data, legacy=legacy)
    if legacy and data.get('theme') == 'light':
        data['theme'] = 'auto'  # the old default; follow the computer from now on
    result = dict(DEFAULTS)
    for k, default in DEFAULTS.items():
        if k not in data:
            continue
        v = data[k]
        if type(v) is not type(default):
            problems.append(k)
            continue
        result[k] = v
    for k, (lo, hi) in BOUNDS.items():
        result[k] = max(lo, min(hi, result[k]))
    for k, choices in CHOICES.items():
        if result[k] not in choices:
            problems.append(k)
            result[k] = DEFAULTS[k]
    for k in REQUIRED_TEXT:
        if not result[k].strip():
            problems.append(k)
            result[k] = DEFAULTS[k]
    if not result['active_template'].strip():
        result['active_template'] = DEFAULTS['active_template']
    if result['prompt'].strip() in {p.strip() for p in OLD_PROMPTS}:
        result['prompt'] = DEFAULTS['prompt']  # an untouched old default gets the improved one
    return result


def legacy_template(data: dict[str, Any], legacy: bool = False) -> tuple[Any, ...]:
    """The 3.1 text template and its switches, to be turned into a 3.2 template.

    Returns ``(text, flags)``; ``text`` is None when the old default was in use.
    """
    if not isinstance(data, dict):
        return None, {}
    data = migrate_settings(data, legacy=legacy)
    text = data.get('template') if isinstance(data.get('template'), str) else None
    if text is not None and '$IngredientsList$' not in text:
        text = None  # 3.1 replaced a template without the list by the default, too
    flags = {k: data[k] for k in LEGACY_FORMATTING_KEYS if type(data.get(k)) is bool}
    return text, flags
