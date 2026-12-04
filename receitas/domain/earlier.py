"""What the card says about a recipe already made on an earlier day (no files read here).

``row['earlier']`` is filled by ``storage/earlier.find_earlier`` when links are added.
"""

from __future__ import annotations

from datetime import date
from typing import Any

Row = dict[str, Any]


def active(row: Row) -> Row | None:
    """The earlier document to mention on this row, or None (no earlier one, or she chose already)."""
    earlier = row.get('earlier')
    if not isinstance(earlier, dict) or earlier.get('ignored'):
        return None
    if row.get('approved') or row.get('file'):
        return None  # she decided to make it again today
    return earlier


def short_date(iso: str) -> str:
    """'12/03' (and the year when it isn't this year: '12/03/2025')."""
    try:
        day = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f'{day:%d/%m}' if day.year == date.today().year else f'{day:%d/%m/%Y}'


def waiting(earlier: Row) -> bool:
    """True when the other day has this recipe still without a document (3.13); else it was made."""
    return earlier.get('kind') == 'waiting'


def notice(earlier: Row) -> str:
    """The sentence on the card and in the review panel."""
    if waiting(earlier):
        return f'Esta receita também está na lista de {short_date(earlier["day"])}, ainda sem documento.'
    return f'Você já fez esta receita em {short_date(earlier["day"])}.'
