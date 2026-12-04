"""Bringing the 3.1 text template (``$Link$`` …) over as a section template."""

from __future__ import annotations

from typing import Any

from receitas.documents.templates.builtins import classic_template
from receitas.documents.templates.schema import FORMAT_VERSION, MIGRATED_NAME, plain

LEGACY_TEMPLATE = """
$Link$
$ChannelName$

$RecipeNameCapitalized$

Como fazer $RecipeName$

Para a receita de $RecipeName$,

Ingredientes da receita de $RecipeName$

$IngredientsList$

Modo de preparo


$SocialText$

SUBTITULO

Receita escrita por $Author$ em {date}.

Referência:
$Link$
"""


LEGACY_FLAGS = {
    'ingredient_bullets': True,
    'video_hyperlinks': True,
    'channel_on_next_line': True,
    'social_hyperlink': True,
}


_LEGACY_WILDCARDS = (
    ('$RecipeNameCapitalized$', '{titulo}'),
    ('$RecipeName$', '{receita}'),
    ('$ChannelName$', '{canal}'),
    ('$Link$', '{link}'),
    ('{date}', '{data}'),
    ('$IngredientsList$', '{ingredientes}'),
    ('$Author$', '{autor}'),
    ('$SocialHandle$', '{perfil}'),
    ('$SocialText$', '{divulgacao}'),
)


def legacy_text(template: str, flags: dict[str, Any] | None = None) -> str:
    """Turn a 3.1 text template and its switches into wildcard text (same paragraphs)."""
    from receitas.documents.formatting import migrate_template

    flags = dict(LEGACY_FLAGS, **(flags or {}))
    text = migrate_template(template).replace('\r\n', '\n')
    if not flags['channel_on_next_line']:
        text = text.replace('$Link$\n$ChannelName$', '$Link$ - $ChannelName$')
    for old, new in _LEGACY_WILDCARDS:
        text = text.replace(old, new)
    return text.strip('\n')


def from_legacy(template: str | None, flags: dict[Any, Any] | None = None) -> dict[str, Any] | None:
    """The template a 3.1 installation used, or None when it was the untouched default.

    The untouched default becomes "Modelo Padrão". If only the switches changed, the
    built-in sections are copied with those switches. A text template edited by hand
    turns into a single "Texto livre" section with the very same lines, so every
    document keeps looking exactly as before.
    """
    from receitas.documents.formatting import migrate_template

    flags = dict(LEGACY_FLAGS, **{k: v for k, v in (flags or {}).items() if k in LEGACY_FLAGS})
    options = {
        'video_links': bool(flags['video_hyperlinks']),
        'profile_links': bool(flags['social_hyperlink']),
    }
    bullets = 'bullet' if flags['ingredient_bullets'] else 'none'
    untouched = migrate_template(template or LEGACY_TEMPLATE).replace('\r\n', '\n').strip(
        '\n'
    ) == LEGACY_TEMPLATE.strip('\n')
    if untouched and flags == LEGACY_FLAGS:
        return None
    if untouched:
        result = classic_template()
        if not flags['channel_on_next_line']:
            result['sections'][0]['text'] = '{link} - {canal}'
        result['sections'][4]['style']['list'] = bullets
    else:
        result = {
            'version': FORMAT_VERSION,
            'sections': [
                plain(
                    'text', legacy_text(template or LEGACY_TEMPLATE, flags), list=bullets, blank_after=False
                )
            ],
        }
    result.update(name=MIGRATED_NAME, options=options)
    return result
