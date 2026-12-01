"""Recipe links waiting in the clipboard: what is new, and how to say it."""

from __future__ import annotations

import hashlib
from typing import Any

from receitas.domain.parsing import parse_email

MAX_CHARS = 200_000  # bigger texts are cut before looking at them (they're never a list of links)


def fingerprint(text: str) -> str:
    """A short, stable signature of the clipboard text (only this is remembered, never the text)."""
    return hashlib.sha256((text or '')[:MAX_CHARS].encode('utf-8', 'replace')).hexdigest()[:32]


def new_recipes(
    text: str, known_ids: set[Any] | set[str], dismissed: list[str] | tuple[()] = ()
) -> list[Any]:
    """Recipes in ``text`` that are not in the list, the paste box, or already turned down."""
    rows, _ = parse_email((text or '')[:MAX_CHARS])
    skip = set(known_ids) | set(dismissed)
    return [r for r in rows if r['id'] not in skip]


def message(count: int) -> str:
    """The question shown when copied text contains recipe links."""
    if count == 1:
        return 'Encontrei 1 receita na sua área de transferência. Deseja adicioná-la à lista?'
    return f'Encontrei {count} receitas na sua área de transferência. Deseja adicioná-las à lista?'
