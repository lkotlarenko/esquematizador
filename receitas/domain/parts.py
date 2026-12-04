"""Recipes in parts: "Massa:", "Recheio:", "Frango:", "Para a cobertura:".

A part heading is a short line that names a part of the recipe instead of being an ingredient.
The lists keep these headings in their place, in the order of the description: the ingredients of
one part are never mixed with another's (in the list, in the shuffle or in ``{ingredientes_linha}``).
"""

from __future__ import annotations

import re

# The headings everyone uses, also without the colon ("Massa", "Para o recheio").
KNOWN = re.compile(
    r'^(?:ingredientes\s+)?(?:(?:para|da|do|de)\s+(?:a|o|as|os)?\s*)?'
    r'(?:massa|recheio|cobertura|calda|molho|creme|farofa|ganache|finaliza[çc][ãa]o|montagem|decora[çc][ãa]o|'
    r'marinada|base|merengue|tempero|caldo|frango|carne|peixe|salada|acompanhamento|dough|filling|topping|sauce)'
    r'(?:\s+(?:da|do|de|das|dos)\s+[^:]+)?\s*:?$',
    re.I,
)
# "Ingredientes:" on its own names the whole list, not a part.
GENERAL = re.compile(
    r'^(?:lista\s+de\s+)?ingredientes(?:\s+da\s+receita)?\s*:?$|^voc[êe] vai precisar(?: de)?\s*:?$', re.I
)
_LEAD = re.compile(r'^[\W_]+', re.UNICODE)  # bullets, emojis, "#", "-" in front of a heading


def plain_heading(text: str) -> str:
    """The heading without bullets or emojis in front: '🍗 Frango:' → 'Frango:'."""
    return _LEAD.sub('', text.strip()).strip()


def is_heading(text: str) -> bool:
    """True for a line that names a part of the recipe (or the whole list), not an ingredient.

    A known part name ("Massa", "Para o recheio:"), or any short line ending in ":" with no numbers
    ("Frango:", "Molho branco:", "Para decorar:").
    """
    core = plain_heading(text)
    if not core or len(core) > 60:
        return False
    if GENERAL.match(core) or KNOWN.match(core):
        return True
    words = core.rstrip(':').split()
    return core.endswith(':') and 1 <= len(words) <= 6 and not re.search(r'\d', core)


def is_part(text: str) -> bool:
    """A heading of one part (not the general "Ingredientes:")."""
    return is_heading(text) and not GENERAL.match(plain_heading(text))
