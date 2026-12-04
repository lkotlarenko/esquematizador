"""A small summary of each saved day, so searching and the statistics stay fast for years.

A day's file (``days/<iso>.json``) keeps everything about each recipe, including the video
description and what was said in it; a year of them is tens of megabytes. Next to it,
``indice/<iso>.json`` keeps only what search, the statistics and "Você já fez esta receita" need:
names, channel, ingredients, status, metrics and where the documents went (on this computer and on
Google Drive).

The summary is a cache. It remembers the size and change time of the day file it was made from;
whenever they differ (the day was saved by any part of the app, restored from a copy, or the
summary is missing or damaged) it is rebuilt from the day file. Saving a day also refreshes it
right away, so the rebuild is rarely needed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from receitas.storage.files import atomic_json

FOLDER = 'indice'
FIELDS = (
    'id',
    'name',
    'video_title',
    'channel',
    'ingredients',
    'status',
    'extraction_status',
    'source_kind',
    'metrics',
    'file',
    'uploaded',
    'created',
)

Row = dict[str, Any]


def summary_row(row: Row) -> Row:
    """The part of a recipe kept in the summary."""
    return {k: row[k] for k in FIELDS if k in row}


def _stamp(path: Path) -> list[int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return [stat.st_size, stat.st_mtime_ns]


def day_file(home: str | Path, iso: str) -> Path:
    """Where a day's recipes are saved."""
    return Path(home) / 'days' / f'{iso}.json'


def index_file(home: str | Path, iso: str) -> Path:
    """Where a day's summary is kept."""
    return Path(home) / FOLDER / f'{iso}.json'


def refresh(home: str | Path, iso: str, rows: list[Row] | None = None) -> list[Row]:
    """Write the summary for a day from its rows (read from the day file when not given)."""
    source = day_file(home, iso)
    if rows is None:
        try:
            data = json.loads(source.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            data = []
        rows = [r for r in data if isinstance(r, dict) and r.get('id')] if isinstance(data, list) else []
    summary = [summary_row(r) for r in rows if isinstance(r, dict)]
    stamp = _stamp(source)
    if stamp is not None:
        try:
            atomic_json(index_file(home, iso), {'stamp': stamp, 'rows': summary})
        except OSError:
            pass  # only a cache: search reads the day file next time
    return summary


def day_summary(home: str | Path, iso: str) -> list[Row]:
    """The summary of one day, rebuilt when the day file changed since it was made."""
    stamp = _stamp(day_file(home, iso))
    if stamp is None:
        return []
    try:
        data = json.loads(index_file(home, iso).read_text(encoding='utf-8'))
        if isinstance(data, dict) and data.get('stamp') == stamp and isinstance(data.get('rows'), list):
            return [r for r in data['rows'] if isinstance(r, dict) and r.get('id')]
    except (OSError, ValueError, UnicodeError):
        pass
    return refresh(home, iso)


def saved_days(home: str | Path) -> list[str]:
    """Every day with saved recipes, newest first."""
    folder = Path(home) / 'days'
    if not folder.is_dir():
        return []
    days = []
    for path in folder.glob('*.json'):
        iso = path.stem
        if len(iso) == 10 and iso[4] == '-' and iso[7] == '-' and iso.replace('-', '').isdigit():
            days.append(iso)
    return sorted(days, reverse=True)


def all_summaries(home: str | Path) -> dict[str, list[Row]]:
    """Every day that has recipes, with its summary: ``{iso: [rows]}`` (damaged days are left out)."""
    days = {iso: day_summary(home, iso) for iso in saved_days(home)}
    return {iso: rows for iso, rows in days.items() if rows}


def find_video(home: str | Path, video_id: str, skip_day: str | None = None) -> tuple[str, Row] | None:
    """The most recent other day that already has this video, with its summary (or None)."""
    for iso in saved_days(home):
        if iso == skip_day:
            continue
        for row in day_summary(home, iso):
            if row.get('id') == video_id:
                return iso, row
    return None
