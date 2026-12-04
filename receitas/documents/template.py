"""Fill a template with one recipe: a list of paragraphs with their look.

The same paragraphs feed the Word writer, the preview in the template editor and
the recipe preview window, so what the user sees is what ends up in Word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from receitas.documents.casing import apply_to_pieces, spans, strip_tags
from receitas.documents.formatting import is_ingredient, options, recipe_title
from receitas.documents.templates import OPTIONAL_WILDCARDS, STYLE_DEFAULTS, WILDCARD_NAMES, default_template
from receitas.documents.updater import TRANSCRIPT_LABEL, block_lines, ingredient_block
from receitas.documents.variables import TOKEN, tokens_in
from receitas.domain.names import fingerprint, inline_line
from receitas.storage.files import xml_safe

BOOKMARK = 'Ingredientes'


VIDEO_URL = 'https://www.youtube.com/watch?v='


@dataclass
class Paragraph:
    """One paragraph of a filled template: its text, look and role, shared by Word and the preview."""

    text: str
    style: dict[str, Any]
    # text: ordinary line · item: one ingredient · listed: a line of a bulleted/numbered
    # section · warning: CONFERIR LISTA · label: transcript note · blank: empty line
    role: str = 'text'
    links: dict[str, str] = field(default_factory=dict)
    section: int = -1
    bookmark_start: bool = False
    bookmark_end: bool = False


SAMPLE_RECIPE: dict[str, Any] = {
    'id': 'AbCdEfGhIjK',
    'name': 'Bolo de cenoura com cobertura de chocolate',
    'channel': 'Cozinha de Exemplo',
    'ingredients': '3 cenouras médias\n3 ovos\n1 xícara de óleo\n2 xícaras de açúcar\n'
    '2 xícaras de farinha de trigo\n1 colher (sopa) de fermento em pó',
    'source_kind': 'description',
}
# The names the model would give, so the preview shows the real result without asking it.
SAMPLE_RECIPE['inline_names'] = {
    'for': fingerprint(SAMPLE_RECIPE['ingredients']),
    'names': ['cenouras', 'ovos', 'óleo', 'açúcar', 'farinha de trigo', 'fermento em pó'],
}


def without_quantities(settings: dict[str, Any] | None) -> bool:
    """Whether ``{ingredientes_linha}`` shows only the names (Configurações → Inteligência artificial)."""
    return bool((settings or {}).get('inline_without_quantities', True))


def values_for(
    recipe: dict[str, Any], iso: str, author: str = '', brand: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The wildcard values (``{titulo}``, ``{link}``, ``{ingredientes}``…) for one recipe."""
    opts = options(brand)
    name = recipe_title(recipe['name']) or f'Receita {recipe["id"]}'
    handle = opts['social_handle'].strip()
    promo = opts['social_text'].replace('$SocialHandle$', handle).replace('{perfil}', handle)
    return {
        '{titulo}': name,
        '{receita}': name.lower(),
        '{canal}': recipe['channel'] or '[Canal não identificado]',
        '{link}': VIDEO_URL + recipe['id'],
        '{data}': date.fromisoformat(iso).strftime('%d/%m/%Y'),
        '{preparo}': '',
        '{ingredientes_linha}': inline_line(recipe, without_quantities(opts)),
        '{autor}': (author or '').strip(),
        '{perfil}': handle,
        '{divulgacao}': promo if handle else '',
    }


# The built-in words, then any other ``{name}`` (her own variables, see documents/variables.py).
_PATTERN = re.compile('|'.join(re.escape(w) for w in WILDCARD_NAMES) + '|' + TOKEN.pattern)


PROTECTED = ('{link}', '{perfil}')
# Built-in words that also work inside the options of her own variables ("Hoje tem {receita}!").
# The list and the step-by-step stand on their own lines, so inside an option they stay as typed.
INSIDE_OPTIONS = tuple(w for w in WILDCARD_NAMES if w not in ('{ingredientes}', '{preparo}'))
STAND_ALONE = ('{ingredientes}', '{preparo}')
# Her variables may use her other variables ("{intro}" = "Olá! {saudacao}"), up to this many levels.
# A variable that comes back to itself ({a} → {b} → {a}), or one nested deeper, is left blank there.
MAX_NESTING = 4


def builtin_values(values: dict[str, Any]) -> dict[str, Any]:
    """Only the built-in words, for filling in the text of her options."""
    return {w: values[w] for w in INSIDE_OPTIONS if w in values}


def _mine(name: str, values: dict[str, Any]) -> bool:
    """A variable of hers (not a built-in word) with a value in this document."""
    return name not in WILDCARD_NAMES and name in values


def resolved(name: str, values: dict[str, Any], chain: frozenset[str] = frozenset(), depth: int = 0) -> str:
    """The plain text her variable ``name`` becomes, with her variables inside it filled in
    (built-in words stay as they are; this is for deciding which lines are kept)."""
    if name in chain or depth >= MAX_NESTING:
        return ''
    text = str(values.get(name, ''))
    inner = chain | {name}
    return TOKEN.sub(
        lambda m: resolved(m.group(), values, inner, depth + 1) if _mine(m.group(), values) else m.group(),
        text,
    )


def expanded(text: str, values: dict[str, Any]) -> str:
    """A line with the text of her variables put in place (to decide which lines are kept)."""
    return text + ''.join(' ' + resolved(t, values) for t in tokens_in(text) if t in values)


def pieces_for(
    text: str,
    values: dict[str, Any],
    handle: str,
    chain: frozenset[str] = frozenset(),
    depth: int = 0,
) -> list[tuple[str, bool]]:
    """``[(text, protected)]`` for a piece of a line: wildcards filled in, links and profile protected.

    The text of her own variables may hold built-in words and her other variables; they are filled
    in too (``chain`` holds the variables being filled, ``depth`` how deep), never looping: a
    variable that comes back to itself, or one nested deeper than ``MAX_NESTING``, is left blank.
    """
    out: list[tuple[str, bool]] = []
    end = 0
    for match in _PATTERN.finditer(text):
        if match.start() > end:
            out.append((text[end : match.start()], False))
        name = match.group()
        value = values.get(name, name)  # a word in braces that means nothing stays as typed
        if _mine(name, values):
            if name in chain or depth >= MAX_NESTING:
                pass  # comes back to itself, or too deep: blank here, never an endless loop
            elif '{' in str(value):
                out += pieces_for(str(value), values, handle, chain | {name}, depth + 1)
            else:
                out.append((str(value), False))
        elif chain and name in STAND_ALONE:
            out.append((name, False))  # inside an option, the list and the step-by-step stay as typed
        elif name in PROTECTED:
            out.append((value, True))
        elif name == '{divulgacao}' and handle and handle in value:
            before, _, after = value.partition(handle)
            out += [(before, False), (handle, True), (after, False)]
        else:
            out.append((value, False))
        end = match.end()
    if end < len(text):
        out.append((text[end:], False))
    return [(t, p) for t, p in out if t]


def cased_line(line: str, values: dict[str, Any], section_case: str, handle: str = '') -> str:
    """Fill in a line and apply the section's case, then the case of each wrapped piece."""
    parts = [(mode, pieces_for(text, values, handle)) for mode, text in spans(line)]
    flat = [(t, p or mode is not None) for mode, ps in parts for t, p in ps]
    cased = apply_to_pieces(flat, section_case)
    out, k = [], 0
    for mode, ps in parts:
        texts = cased[k : k + len(ps)]
        if mode is not None:
            texts = apply_to_pieces(list(zip(texts, [p for _, p in ps], strict=True)), mode)
        out.extend(texts)
        k += len(ps)
    return ''.join(out)


def render(
    recipe: dict[str, Any],
    template: dict[str, Any] | None = None,
    iso: str | None = None,
    warning: bool = False,
    author: str = '',
    brand: dict[Any, Any] | None = None,
    variables: dict[str, str] | None = None,
) -> list[Paragraph]:
    """Paragraphs for one recipe. ``brand`` holds the social settings (handle, url, text);
    ``variables`` the values of her own variables for this recipe (``{'{intro}': 'Oi!'}``)."""
    template = template or default_template()
    iso = iso or date.today().isoformat()
    opts = options(brand)
    values = {**(variables or {}), **values_for(recipe, iso, author, opts)}
    handle, url = opts['social_handle'].strip(), opts['social_url'].strip()
    link = values['{link}']
    sections = template['sections']
    paragraphs: list[Paragraph] = []
    marked = False
    for index, sec in enumerate(sections):
        style = sec['style']
        if not sec['text'].strip():
            continue  # an empty section adds nothing, not even its blank line
        lines = sec['text'].split('\n')
        has_list = any(strip_tags(line).strip() == '{ingredientes}' for line in lines)
        section_case = style.get('case', 'original')
        for line in lines:
            full = expanded(line, values)  # with the words her variables bring in
            if any(w in full and not values[w] for w in (*OPTIONAL_WILDCARDS, '{ingredientes_linha}')):
                continue  # no half sentences while the name, the profile or the list is empty
            if any(t in values and not resolved(t, values).strip() for t in tokens_in(line)):
                continue  # her variable is empty or was deleted: same rule
            bare = strip_tags(line).strip()
            if bare == '{ingredientes}':
                case = next((m for m, t in spans(line) if m and '{ingredientes}' in t), None) or section_case
                block = block_lines(
                    recipe['ingredients'],
                    warning,
                    recipe.get('source_kind', 'description'),
                    bullets=style['list'] != 'none',
                    case=case,
                )
                start = len(paragraphs)
                for item in block:
                    item = xml_safe(item)
                    if item == TRANSCRIPT_LABEL:
                        role = 'label'
                    elif item.strip() == 'CONFERIR LISTA:':
                        role = 'warning'
                    elif is_ingredient(item.lower()):
                        role = 'item'
                    else:
                        role = 'text'
                    paragraphs.append(Paragraph(item, style, role, section=index))
                if not marked and len(paragraphs) > start:
                    paragraphs[start].bookmark_start = True
                    paragraphs[-1].bookmark_end = True
                    marked = True
                continue
            if bare == '{preparo}':
                paragraphs.append(Paragraph('', style, 'blank', section=index))
                continue
            links = {}
            if template['options']['video_links'] and '{link}' in full:
                links[link] = link
            if (
                template['options']['profile_links']
                and handle
                and url
                and ('{divulgacao}' in full or '{perfil}' in full)
            ):
                links[handle] = url
            if '{ingredientes}' in line:  # beside other words: plain text, as 3.1 did
                values['{ingredientes}'] = '\n'.join(
                    ingredient_block(
                        recipe['ingredients'],
                        warning,
                        recipe.get('source_kind', 'description'),
                        bullets=style['list'] != 'none',
                    )
                )
            text = xml_safe(cased_line(line, values, section_case, handle))
            for part in text.split('\n'):
                role = 'listed' if style['list'] != 'none' and not has_list and part.strip() else 'text'
                paragraphs.append(Paragraph(part, style, role, dict(links), section=index))
        if style['blank_after'] and index < len(sections) - 1:
            paragraphs.append(Paragraph('', dict(STYLE_DEFAULTS), 'blank', section=index))

    # Like 3.1, blank lines at the very start or end of the document are left out.
    def blank(p: Paragraph) -> bool:
        return not p.text and p.role in ('text', 'blank') and not (p.bookmark_start or p.bookmark_end)

    while paragraphs and blank(paragraphs[-1]):
        paragraphs.pop()
    while paragraphs and blank(paragraphs[0]):
        paragraphs.pop(0)
    return paragraphs


def render_text(
    recipe: dict[str, Any],
    template: dict[str, Any] | None = None,
    iso: str | None = None,
    warning: bool = False,
    author: str = '',
    brand: dict[Any, Any] | None = None,
    variables: dict[str, str] | None = None,
) -> str:
    """The document as plain text, one paragraph per line."""
    return '\n'.join(p.text for p in render(recipe, template, iso, warning, author, brand, variables))
