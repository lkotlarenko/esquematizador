"""Recipe links waiting in the clipboard: what is new, and how to say it."""

import hashlib

from receitas.domain.parsing import parse_email

MAX_CHARS = 200_000  # bigger texts are cut before looking at them (they're never a list of links)


def fingerprint(text):
    """A short, stable signature of the clipboard text (only this is remembered, never the text)."""
    return hashlib.sha256((text or '')[:MAX_CHARS].encode('utf-8', 'replace')).hexdigest()[:32]


def new_recipes(text, known_ids, dismissed=()):
    """Recipes in ``text`` that are not in the list, the paste box, or already turned down."""
    rows, _ = parse_email((text or '')[:MAX_CHARS])
    skip = set(known_ids) | set(dismissed)
    return [r for r in rows if r['id'] not in skip]


def message(count):
    if count == 1:
        return 'Encontrei 1 receita na sua área de transferência. Deseja adicioná-la à lista?'
    return f'Encontrei {count} receitas na sua área de transferência. Deseja adicioná-las à lista?'
