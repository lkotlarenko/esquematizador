"""Find recipes from earlier days by name, channel or ingredient."""

import json
import unicodedata
from datetime import date, timedelta
from pathlib import Path

LIMIT = 200


def plain(text):
    """Lower case without accents, so "acucar" finds "açúcar"."""
    text = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(c for c in text if not unicodedata.combining(c))


def search_days(home, query='', today=None, recent_days=7, limit=LIMIT):
    """Matching recipes, newest day first: ``[(iso, row), ...]``.

    With an empty query it lists the recipes of the last ``recent_days`` days
    ("Receitas desta semana"). Days whose file can't be read are skipped.
    """
    folder = Path(home) / 'days'
    if not folder.is_dir():
        return []
    today = date.fromisoformat(today) if today else date.today()
    words = plain(query).split()
    since = (today - timedelta(days=recent_days - 1)).isoformat()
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


def all_days(home):
    """Every day's saved recipes, ``{iso: [rows]}``, for the statistics. Unreadable days are skipped."""
    folder = Path(home) / 'days'
    days = {}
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
