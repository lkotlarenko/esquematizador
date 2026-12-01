"""Small text helpers shared by the whole app."""

import unicodedata


def plain(text: object) -> str:
    """Lower case without accents, so "acucar" matches "açúcar" (``None`` → "")."""
    folded = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(c for c in folded if not unicodedata.combining(c))
