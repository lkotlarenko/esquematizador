"""Find recipes from earlier days by name, channel or ingredient.

Both search and the statistics read the small per-day summaries (``storage/index.py``) instead
of the full day files, so they stay quick with years of history.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from receitas.domain.text import plain
from receitas.storage import index

LIMIT = 200


def search_days(
    home: Path | str, query: str = '', today: str | None = None, recent_days: int = 7, limit: int = LIMIT
) -> list[Any]:
    """Matching recipes, newest day first: ``[(iso, row), ...]`` (rows are the summaries).

    With an empty query it lists the recipes of the last ``recent_days`` days
    ("Receitas desta semana"). Days whose file can't be read are skipped.
    """
    day = date.fromisoformat(today) if today else date.today()
    words = plain(query).split()
    since = (day - timedelta(days=recent_days - 1)).isoformat()
    found = []
    for iso in index.saved_days(home):
        if not words and iso < since:
            break
        for row in index.day_summary(home, iso):
            text = plain(
                ' '.join(str(row.get(k, '')) for k in ('name', 'video_title', 'channel', 'ingredients'))
            )
            if all(w in text for w in words):
                found.append((iso, row))
                if len(found) >= limit:
                    return found
    return found


def all_days(home: Path | str) -> dict[str, list[dict[str, Any]]]:
    """Every day's saved recipes (summaries), ``{iso: [rows]}``, for the statistics."""
    return dict(sorted(index.all_summaries(home).items()))
