"""Validate and migrate settings loaded from disk."""

from receitas.config.defaults import DEFAULTS
from receitas.documents.formatting import migrate_settings


def clean_settings(data, legacy=False):
    """Validate settings and migrate older formats without hardcoding anyone's details.

    ``legacy`` marks data from the pre-3.0 ``settings.json``. Those files stored only
    values the user changed, so missing promo text falls back to the phrase that was
    the default back then, keeping existing documents identical.
    """
    if not isinstance(data, dict):
        raise ValueError('Configuração inválida')

    data = migrate_settings(data, legacy=legacy)
    result = dict(DEFAULTS)
    for k, default in DEFAULTS.items():
        if k not in data:
            continue
        v = data[k]
        if type(v) is not type(default):
            raise ValueError('Tipo inválido nas configurações')
        result[k] = v
    for k, lo, hi in [('workers', 1, 6), ('font_size', 10, 16)]:
        result[k] = max(lo, min(hi, result[k]))
    for k, choices in [
        ('theme', ('light', 'dark')),
        ('drive_mode', ('off', 'sync', 'api')),
        ('effort', ('balanced', 'fast', 'careful')),
    ]:
        if result[k] not in choices:
            raise ValueError('Opção desconhecida nas configurações')
    if (
        any(not result[k].strip() for k in ('output', 'model', 'cleanup_model', 'prompt'))
        or '$IngredientsList$' not in result['template']
    ):
        raise ValueError('Configuração incompleta')
    return result
