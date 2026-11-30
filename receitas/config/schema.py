"""Validate and migrate settings loaded from disk."""

from receitas.config.defaults import DEFAULTS
from receitas.documents.formatting import migrate_settings

REQUIRED_TEXT = ('output', 'model', 'cleanup_model', 'prompt')
CHOICES = {
    'theme': ('auto', 'light', 'dark'),
    'drive_mode': ('off', 'sync', 'api'),
    'effort': ('balanced', 'fast', 'careful'),
}
BOUNDS = {'workers': (1, 6), 'font_size': (10, 20)}


def clean_settings(data, legacy=False, problems=None):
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
    if '$IngredientsList$' not in result['template']:
        problems.append('template')
        result['template'] = DEFAULTS['template']
    return result
