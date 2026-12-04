"""Small text helpers shared by the whole app."""

import unicodedata


def plain(text: object) -> str:
    """Lower case without accents, so "acucar" matches "açúcar" (``None`` → "")."""
    folded = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(c for c in folded if not unicodedata.combining(c))


def word(n: float, one: str, many: str | None = None) -> str:
    """The word for ``n`` things: ``word(1, 'receita')`` → 'receita', ``word(3, 'receita')`` → 'receitas'."""
    return one if n == 1 else (many if many is not None else one + 's')


def plural(n: float, one: str, many: str | None = None) -> str:
    """The number and the word: '1 receita', '3 receitas', '2 variáveis' (with ``many``)."""
    return f'{n} {word(n, one, many)}'
