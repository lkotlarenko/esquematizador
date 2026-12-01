"""Find recipes from earlier days by name, channel or ingredient."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from receitas.domain.text import plain

LIMIT = 200


def search_days(
    home: Path | str, query: str = '', today: str | None = None, recent_days: int = 7, limit: int = LIMIT
) -> list[Any]:
    """Matching recipes, newest day first: ``[(iso, row), ...]``.

    With an empty query it lists the recipes of the last ``recent_days`` days
    ("Receitas desta semana"). Days whose file can't be read are skipped.
    """
    folder = Path(home) / 'days'
    if not folder.is_dir():
        return []
    day = date.fromisoformat(today) if today else date.today()
    words = plain(query).split()
    since = (day - timedelta(days=recent_days - 1)).isoformat()
    found = []
    for path in sorted(folder.glob('*.json'), reverse=True):
        iso = path.stem
        try:
            date.fromisoformat(iso)
        except ValueError:
            continue
        if not words and iso < since:
            break
        try:
            rows = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            continue
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not row.get('id'):
                continue
            text = plain(
                ' '.join(str(row.get(k, '')) for k in ('name', 'video_title', 'channel', 'ingredients'))
            )
            if all(w in text for w in words):
                found.append((iso, row))
                if len(found) >= limit:
                    return found
    return found


def all_days(home: Path | str) -> dict[str, list[dict[str, Any]]]:
    """Every day's saved recipes, ``{iso: [rows]}``, for the statistics. Unreadable days are skipped."""
    folder = Path(home) / 'days'
    days: dict[str, list[dict[str, Any]]] = {}
    if not folder.is_dir():
        return days
    for path in sorted(folder.glob('*.json')):
        try:
            date.fromisoformat(path.stem)
            rows = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            continue
        if isinstance(rows, list):
            days[path.stem] = [r for r in rows if isinstance(r, dict)]
    return days
