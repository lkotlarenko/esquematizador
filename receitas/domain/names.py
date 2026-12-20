"""Ingredient names without the measures, for ``{ingredientes_linha}`` (3.17).

``{ingredientes_linha}`` puts the ingredients in a sentence. With the option on (Configurações →
Inteligência artificial, on by default), it keeps only what they are: "250 g de farinha de trigo,
150 ml de leite" becomes "farinha de trigo, leite". The normal list (``{ingredientes}``) never
changes and keeps every measure.

A small, fast model writes the names (it understands "3 xícaras ou 375 g de farinha", "1 lata de
leite condensado"…). Its answer is checked line by line and kept on the recipe, tied to the exact
list it was made from, so the preview, an approval or a new document never ask again; a list she
edits later gets new names. When the model can't be reached, ``strip_quantity`` does the same job
here, by rules, so a document is never held up.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any

from receitas.documents.formatting import ingredient_text, is_ingredient
from receitas.domain.parts import is_part, plain_heading
from receitas.domain.prompts import NAMES_PROMPT
from receitas.domain.sanitize import clean, clean_line

# --- the measures, by rules (the fallback) --------------------------------------------------

_NUMBER = r'(?:\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?|[½⅓⅔¼¾⅛]|meia|meio|uma?|dois|duas|três|tres|quatro|cinco|seis)'
_UNITS = (
    r'kg|g|gr|grs|gramas?|mg|ml|l|litros?|xíc(?:ara)?s?\.?|xic(?:ara)?s?\.?|colher(?:es)?|colh\.?|'
    r'cs|cc|csp|cdc|copos?|latas?|caixas?|caixinhas?|pacotes?|pct\.?|potes?|vidros?|garrafas?|'
    r'pitadas?|dentes?|unidades?|un\.?|und\.?|fatias?|folhas?|ramos?|maços?|tabletes?|sachês?|'
    r'envelopes?|cubos?|punhados?|fios?|gotas?|doses?|tiras?|pedaços?|pedacinhos?|talos?|cabeças?|'
    r'rodelas?|porções?|bandejas?|saquinhos?|pires|conchas?|cálices?'
)
_SIZE = (
    r'(?:\s*\((?:de\s+)?(?:sopa|chá|cha|sobremesa|café|cafe|cheia|rasa|grande|média|media|pequena)[^)]*\))?'
)
_KIND = r'(?:\s+(?:de\s+)?(?:sopa|chá|cha|sobremesa|café|cafe)\b)?(?:\s+(?:cheias?|rasas?|bem\s+cheias?))?'
_AMOUNT = re.compile(
    rf'^\s*(?:{_NUMBER}\s*(?:a|e|ou|-|–)\s*)?{_NUMBER}\s*(?:{_UNITS})?\b\.?{_SIZE}{_KIND}'
    rf'(?:\s*(?:ou|/)\s*{_NUMBER}\s*(?:{_UNITS})\b\.?{_SIZE}{_KIND})*\s*',
    re.IGNORECASE,
)
_LONE_UNIT = re.compile(rf'^\s*(?:{_UNITS})\b\.?{_SIZE}{_KIND}\s+(?=de\s)', re.IGNORECASE)
_OF = re.compile(r'^\s*(?:de|do|da|dos|das)\s+', re.IGNORECASE)
_TAIL = re.compile(
    r'\s*(?:,\s*)?(?:a\s+gosto|q\.?\s*b\.?|quanto\s+baste|opcional|\(opcional\)|para\s+untar|'
    r'para\s+polvilhar|para\s+decorar)\s*$',
    re.IGNORECASE,
)
_BRACKETS = re.compile(r'\s*\((?:[^()]*\d[^()]*)\)')  # "(200 g)", "(1 xícara)": measures in brackets


def strip_quantity(item: str) -> str:
    """The ingredient without its measure: "2 xícaras (chá) de farinha de trigo" → "farinha de trigo"."""
    text = ' '.join(item.split())
    text = _BRACKETS.sub('', text)
    for _ in range(2):  # "1 lata (395 g) de leite condensado", "3xícaras ou 375g de farinha"
        before = text
        text = _AMOUNT.sub('', text, count=1)
        text = _LONE_UNIT.sub('', text, count=1)
        text = _OF.sub('', text, count=1)
        if text == before:
            break
    text = _TAIL.sub('', text).strip(' ,;.:-–')
    return text or ' '.join(item.split())


# --- one line per ingredient, in order ---------------------------------------------------------


def inline_items(ingredients: str) -> list[tuple[str, str]]:
    """``(part, ingredient)`` for each ingredient of the list, in order; the part is '' at first.

    The same reading ``{ingredientes_linha}`` always used (small letters, without CONFERIR LISTA).
    """
    items: list[tuple[str, str]] = []
    part = ''
    for line in ingredients.lower().split('\n'):
        if is_part(line):
            part = plain_heading(line).rstrip(':').strip()
        elif is_ingredient(line):
            item = ingredient_text(line).strip().rstrip(',;.').strip()
            if item:
                items.append((part, item))
    return items


def join_line(pairs: list[tuple[str, str]]) -> str:
    """``massa: farinha, ovos; recheio: frango`` (parts kept apart, in order)."""
    groups: list[tuple[str, list[str]]] = []
    for part, item in pairs:
        if not groups or groups[-1][0] != part:
            groups.append((part, []))
        groups[-1][1].append(item)
    return '; '.join((f'{label}: ' if label else '') + ', '.join(items) for label, items in groups if items)


def fingerprint(ingredients: str) -> str:
    """Ties saved names to the exact list they were made from (hidden characters don't count, so a
    list cleaned on its way into the document keeps its names; clean lists hash as before)."""
    return hashlib.sha256(clean(ingredients).strip().encode('utf-8')).hexdigest()[:16]


# --- checking the model's answer -----------------------------------------------------------------

SCHEMA: dict[str, Any] = {
    'type': 'object',
    'properties': {'nomes': {'type': 'array', 'items': {'type': 'string'}}},
    'required': ['nomes'],
    'additionalProperties': False,
}

PROMPT = NAMES_PROMPT  # the model's instructions live with the others, in domain/prompts.py


def _plain(text: str) -> set[str]:
    folded = unicodedata.normalize('NFKD', text.lower())
    folded = ''.join(ch for ch in folded if not unicodedata.combining(ch))
    return {w for w in re.findall(r'[a-z]+', folded) if len(w) > 2}


def check_names(items: list[str], reply: Any) -> list[str] | None:
    """The model's names, or None when the answer can't be trusted as a whole.

    One name per item, in order. A name that adds words the item doesn't have (a translation, a
    made-up ingredient) is replaced by the rule-based one, so a single odd answer never shows up.
    """
    names = reply.get('nomes') if isinstance(reply, dict) else None
    if not isinstance(names, list) or len(names) != len(items):
        return None
    checked = []
    for item, name in zip(items, names, strict=True):
        name = clean_line(name).strip(' ,;.:').lower() if isinstance(name, str) else ''
        words = _plain(name)
        if (
            not name
            or len(name) > len(item) + 2
            or not words
            or not words <= _plain(item) | {'picado', 'picada'}
        ):
            name = strip_quantity(item)
        else:
            # A last pass by rules catches a measure the model left ("dentes de alho", "(300 g)").
            name = strip_quantity(name)
        checked.append(name)
    return checked


# --- what goes into the document ---------------------------------------------------------------


def inline_line(recipe: dict[str, Any], without_quantities: bool) -> str:
    """``{ingredientes_linha}``: with the measures, or only the names (saved ones, else by rules)."""
    pairs = inline_items(recipe.get('ingredients', ''))
    if not without_quantities:
        return join_line(pairs)
    saved = recipe.get('inline_names')
    names: list[str] | None = None
    if (
        isinstance(saved, dict)
        and saved.get('for') == fingerprint(recipe.get('ingredients', ''))
        and isinstance(saved.get('names'), list)
        and len(saved['names']) == len(pairs)
    ):
        names = [str(n) for n in saved['names']]
    if names is None:
        names = [strip_quantity(item) for _, item in pairs]
    return join_line([(part, name) for (part, _), name in zip(pairs, names, strict=True)])


def needs_names(recipe: dict[str, Any]) -> bool:
    """True when the recipe has ingredients and no saved names for this exact list."""
    ingredients = recipe.get('ingredients', '')
    if not inline_items(ingredients):
        return False
    saved = recipe.get('inline_names')
    return not (isinstance(saved, dict) and saved.get('for') == fingerprint(ingredients))


INLINE = '{ingredientes_linha}'
_TOKEN = re.compile(r'\{([a-z][a-z0-9_]{0,29})\}')


def uses_inline(template: dict[str, Any] | None, variables: list[dict[str, Any]] | None = None) -> bool:
    """Whether the template shows ``{ingredientes_linha}`` anywhere (otherwise nothing is asked):
    in its own text, or inside one of the variables it uses (hers, or those it carries), however
    deeply one variable uses another."""
    if not template:
        return False
    texts = [str(sec.get('text', '')) for sec in template.get('sections', []) if isinstance(sec, dict)]
    options: dict[str, list[str]] = {}
    for var in [*(template.get('variaveis') or []), *(variables or [])]:
        if isinstance(var, dict) and isinstance(var.get('options'), list):
            options.setdefault(str(var.get('name', '')), [str(o) for o in var['options']])
    seen: set[str] = set()
    while texts:
        text = texts.pop()
        if INLINE in text:
            return True
        for name in _TOKEN.findall(text):
            if name in options and name not in seen:
                seen.add(name)
                texts.extend(options[name])
    return False


def wants_names(settings: dict[str, Any], variables: list[dict[str, Any]] | None = None) -> bool:
    """Ask for names only with the option on and a template that shows ``{ingredientes_linha}``
    (``variables``: her own variables, which the template may use)."""
    return bool(settings.get('inline_without_quantities', True)) and uses_inline(
        settings.get('template_data'), variables
    )
