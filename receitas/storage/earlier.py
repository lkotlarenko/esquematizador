"""'Você já fez esta receita': finding a document made from the same video on an earlier day.

When links are added, each new video is looked up in the day summaries (``storage/index.py``).
If an earlier day already made a document from it, on this computer or on Google Drive, the new
row remembers where (``row['earlier']``) and the card says so. She chooses:

* **Abrir a de antes** opens the earlier document: the file on this computer, else its Google
  Drive link or the copy in the Drive folder, else the folder it was in, else that day's list.
* **Fazer de novo hoje** hides the notice; a new document is made today as usual.

Nothing here changes or replaces the earlier document; a new one always gets its own file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from receitas.domain.earlier import active as active
from receitas.domain.earlier import notice as notice
from receitas.storage import index

Row = dict[str, Any]


def made(row: Row) -> bool:
    """True when that day produced a document (on this computer or on Google Drive)."""
    return bool(row.get('file') or row.get('uploaded'))


def find_earlier(home: str | Path, ids: list[str], skip_day: str) -> dict[str, Row]:
    """For each id that already has a document from another day: where it is (newest day first).

    ``{video_id: {'day': iso, 'name': …, 'file': …, 'uploaded': …}}``. Reads only the small day
    summaries, and stops as soon as every id is found.
    """
    wanted = set(ids)
    found: dict[str, Row] = {}
    for iso in index.saved_days(home):
        if not wanted:
            break
        if iso == skip_day:
            continue
        for row in index.day_summary(home, iso):
            vid = row.get('id')
            if vid in wanted and made(row):
                found[vid] = {
                    'day': iso,
                    'name': row.get('name', ''),
                    'file': row.get('file', ''),
                    'uploaded': row.get('uploaded', ''),
                }
                wanted.discard(vid)
    return found


def open_target(earlier: Row) -> tuple[str, str]:
    """How to show the earlier document: ``('file' | 'link' | 'folder' | 'day', where)``."""
    file = str(earlier.get('file') or '')
    uploaded = str(earlier.get('uploaded') or '')
    if file and Path(file).is_file():
        return 'file', file
    if uploaded.startswith(('https://', 'http://')):
        return 'link', uploaded
    if uploaded and Path(uploaded).is_file():
        return 'file', uploaded  # the copy in the Google Drive folder
    for place in (file, uploaded):
        folder = Path(place).parent if place else None
        if (
            folder is not None
            and Path(place).is_absolute()
            and folder != Path(folder.anchor)
            and folder.is_dir()
        ):
            return 'folder', str(folder)
    return 'day', str(earlier.get('day', ''))
