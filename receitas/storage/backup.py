"""Cópia de segurança: a weekly copy of what lives only in the app, and 'Trazer minhas coisas de volta'.

Her finished recipes live in Google Drive (she writes them there, in Google Docs or Word), so the
copy doesn't duplicate documents. It keeps what exists only inside the app:

* her settings (``config.json`` **without** the YouTube and Groq keys, which stay only on this
  computer, and without the Google Drive sign-in);
* her templates (``templates/``), Minhas variáveis (with the names she retired and where each
  rotation stands);
* a light record of every day (the day summaries: names, channel, ingredients, where the documents
  went), so "Você já fez esta receita" and Estatísticas keep working on a new computer. The video
  descriptions and what was said in the videos stay out: they are big and can be read again.

Where the copy goes: the folder she chose; else, with the Google Drive folder set up, a separate
subfolder inside it (``_Backup Esquematizador``), so the copy reaches the internet without
cluttering the folder where she opens her recipes; else the app's own folder on this computer.

The ``.zip`` is built completely in the app's own folder first and only then moved into place
(with patience when Google Drive holds the folder for a moment), so Drive never sees half a file
and nothing half-made is left behind. The newest ``KEEP`` copies are kept.

Restoring never replaces anything already on this computer: settings are taken only where they
are still the defaults, missing days, templates and variables are added, and a day that exists
in both places gets the recipes it was missing. The copy is checked whole before anything is
written, then read one file at a time (a copy of many years doesn't fill the memory).
"""

from __future__ import annotations

import errno
import json
import os
import shutil
import tempfile
import zipfile
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

from receitas.storage import index
from receitas.storage.files import atomic_json, read_json, replace_file

FOLDER_NAME = '_Backup Esquematizador'  # inside the Google Drive folder
LOCAL_FOLDER = 'Cópias de segurança'  # in the app's own folder, when Google Drive isn't set up
LEGACY_FOLDER = 'Cópias do Esquematizador'  # 3.12 put copies here, next to her documents
PREFIX = 'Esquematizador-copia-'
MANIFEST = 'esquematizador-copia.json'
STATE = 'copia.json'
VARIABLES = 'variables.json'
VARIABLE_STATE = 'variaveis-estado.json'
KEEP = 4
EVERY_DAYS = 7
MAX_FILE = 20 * 1024 * 1024  # a single entry larger than this is not one of ours
SECRET_SETTINGS = ('oauth_file',)
FOLDER_SETTINGS = ('output', 'sync_path')  # taken only when that folder exists on this computer
CROSS_DEVICE_WINERROR = 17  # ERROR_NOT_SAME_DEVICE: the Google Drive folder is another drive (G:)


class BackupError(Exception):
    """A file that isn't one of our copies (or is damaged). The message is plain Portuguese, and
    ``kind`` names its explanation in ``receitas.errors``."""

    def __init__(self, message: str, kind: str = 'backup_damaged') -> None:
        super().__init__(message)
        self.kind = kind


def destination(settings: dict[str, Any], home: str | Path) -> Path:
    """Where copies go: her chosen folder, a subfolder of the Google Drive folder, or the app's folder."""
    chosen = str(settings.get('backup_folder') or '').strip()
    if chosen:
        return Path(chosen).expanduser()
    sync = str(settings.get('sync_path') or '').strip()
    if settings.get('drive_mode') == 'sync' and sync and Path(sync).expanduser().is_dir():
        return Path(sync).expanduser() / FOLDER_NAME
    return Path(home) / LOCAL_FOLDER


def legacy_folders(settings: dict[str, Any]) -> list[Path]:
    """Where 3.12 may have left copies (next to her documents, or in the Google Drive folder)."""
    found = []
    for key in ('output', 'sync_path'):
        value = str(settings.get(key) or '').strip()
        if value:
            folder = Path(value).expanduser() / LEGACY_FOLDER
            if folder not in found:
                found.append(folder)
    return found


def due(home: str | Path, today: date | None = None) -> bool:
    """True when the last copy is a week old (or there was none)."""
    try:
        last = date.fromisoformat(str(read_json(Path(home) / STATE, {}).get('last', '')))
    except (OSError, ValueError, AttributeError):
        return True
    return ((today or date.today()) - last).days >= EVERY_DAYS


def status(home: str | Path) -> dict[str, Any]:
    """What Configurações → Rotina shows: ``{'last': iso, 'where': path, 'failed': iso}`` (any may be missing)."""
    try:
        data = read_json(Path(home) / STATE, {})
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def note_failure(home: str | Path, today: date | None = None) -> bool:
    """Remember that the weekly copy couldn't be made. True only for the first failure after a copy
    that worked (one calm note, never a reminder at every start)."""
    data = status(home)
    first = not data.get('failed')
    data['failed'] = (today or date.today()).isoformat()
    try:
        atomic_json(Path(home) / STATE, data)
    except OSError:
        return False
    return first


def _safe_config(home: Path) -> dict[str, Any]:
    try:
        data = read_json(home / 'config.json', {})
    except (OSError, ValueError):
        data = {}
    settings = dict(data.get('settings', {})) if isinstance(data, dict) else {}
    for key in SECRET_SETTINGS:
        settings.pop(key, None)
    return {'version': data.get('version') if isinstance(data, dict) else None, 'settings': settings}


def _files(home: Path) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    base = home / 'templates'
    if base.is_dir():
        found += [(p, f'templates/{p.name}') for p in sorted(base.glob('*.json')) if p.is_file()]
    for name in (VARIABLES, VARIABLE_STATE):
        if (home / name).is_file():
            found.append((home / name, name))
    return found


def _tidy(folder: Path, patterns: tuple[str, ...]) -> None:
    for pattern in patterns:
        try:
            leftovers = list(folder.glob(pattern))
        except OSError:
            return
        for leftover in leftovers:
            try:
                leftover.unlink()
            except OSError:
                pass


def _move_into(built: Path, final: Path) -> None:
    """Put a finished copy in its place in one step (with patience for Google Drive)."""
    try:
        replace_file(built, final)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV and getattr(exc, 'winerror', None) != CROSS_DEVICE_WINERROR:
            raise
    # Another drive (the Google Drive folder is often G:): copy under a name sync tools skip, then
    # rename it in one step, so Drive never uploads a half-written copy.
    staged = final.with_name(f'~${final.stem}.tmp')
    try:
        with built.open('rb') as src, staged.open('wb') as out:
            shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
        replace_file(staged, final)
    finally:
        staged.unlink(missing_ok=True)
        built.unlink(missing_ok=True)


def _bring_old_copies(settings: dict[str, Any], target: Path) -> None:
    """3.12 kept copies next to her documents: move them to the new place (her folder stays clean)."""
    for folder in legacy_folders(settings):
        try:
            if folder.resolve() == target.resolve() or not folder.is_dir():
                continue
            for old in sorted(folder.glob(f'{PREFIX}*.zip')):
                moved = target / old.name
                if moved.exists():
                    old.unlink()
                else:
                    shutil.move(str(old), str(moved))
            _tidy(folder, (f'{PREFIX}*.zip.part',))
            if not any(folder.iterdir()):
                folder.rmdir()
        except OSError:
            continue  # only tidying: the copies stay where they were


def make_backup(home: str | Path, settings: dict[str, Any], today: date | None = None) -> Path:
    """Write a copy now; returns its path. Old copies beyond ``KEEP`` are removed."""
    home = Path(home)
    target = destination(settings, home)
    target.mkdir(parents=True, exist_ok=True)
    _tidy(target, (f'~${PREFIX}*.tmp', f'{PREFIX}*.zip.part'))  # left by a copy cut short
    _tidy(home, ('.copia-*.zip',))
    day = today or date.today()
    final = target / f'{PREFIX}{day.isoformat()}.zip'
    handle, name = tempfile.mkstemp(prefix='.copia-', suffix='.zip', dir=home)
    os.close(handle)
    built = Path(name)
    try:
        with zipfile.ZipFile(built, 'w', zipfile.ZIP_DEFLATED) as z:
            manifest = {'version': 2, 'made': datetime.now().isoformat(timespec='seconds'), 'light': True}
            z.writestr(MANIFEST, json.dumps(manifest))
            z.writestr('config.json', json.dumps(_safe_config(home), ensure_ascii=False, indent=2))
            for source, member in _files(home):
                z.write(source, member)
            for iso in index.saved_days(home):
                rows = index.day_summary(home, iso)
                if rows:
                    z.writestr(f'days/{iso}.json', json.dumps(rows, ensure_ascii=False))
        _move_into(built, final)
    finally:
        built.unlink(missing_ok=True)
    data = status(home)
    data.pop('failed', None)
    data.update(last=day.isoformat(), where=str(final))
    atomic_json(home / STATE, data)
    _bring_old_copies(settings, target)
    for old in sorted(target.glob(f'{PREFIX}*.zip'))[:-KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return final


def latest(settings: dict[str, Any], home: str | Path) -> Path | None:
    """The newest copy in the usual place (or where 3.12 kept them), to suggest when restoring."""
    copies: list[Path] = []
    for folder in (destination(settings, home), *legacy_folders(settings)):
        try:
            copies += list(folder.glob(f'{PREFIX}*.zip'))
        except OSError:
            continue
    return max(copies, key=lambda p: p.name) if copies else None


def _allowed(name: str) -> bool:
    parts = name.split('/')
    if name in ('config.json', VARIABLES, VARIABLE_STATE, MANIFEST):
        return True
    return (
        len(parts) == 2
        and parts[0] in ('days', 'templates')
        and parts[1].endswith('.json')
        and '..' not in parts[1]
        and '\\' not in parts[1]
        and not parts[1].startswith('.')
    )


def _entries(z: zipfile.ZipFile) -> Iterator[tuple[str, Any]]:
    """Each of our files in the copy, parsed, one at a time."""
    for info in z.infolist():
        if info.is_dir() or not _allowed(info.filename) or info.file_size > MAX_FILE:
            continue
        yield info.filename, json.loads(z.read(info).decode('utf-8'))


def _checked(path: str | Path, use: Any) -> Any:
    """Open a copy, refuse other files, and pass it to ``use``; damage becomes ``BackupError``."""
    try:
        with zipfile.ZipFile(path) as z:
            if MANIFEST not in z.namelist():
                raise BackupError('Este arquivo não é uma cópia do Esquematizador.', 'backup_not_ours')
            return use(z)
    except (zipfile.BadZipFile, OSError, ValueError, UnicodeError, EOFError) as exc:
        if isinstance(exc, BackupError):
            raise
        raise BackupError('Não consegui abrir este arquivo de cópia. Ele pode estar incompleto.') from None


def read_backup(path: str | Path) -> dict[str, Any]:
    """Everything in a copy, checked: ``{name: parsed JSON}``. Raises ``BackupError``."""
    return _checked(path, lambda z: dict(_entries(z)))


def restore_backup(home: str | Path, path: str | Path, defaults: dict[str, Any]) -> dict[str, int]:
    """Bring a copy's contents in without replacing anything. Returns what was added."""
    home = Path(home)
    added = {'days': 0, 'recipes': 0, 'templates': 0, 'variables': 0, 'settings': 0}

    def check(z: zipfile.ZipFile) -> None:
        for _name, _data in _entries(z):  # the whole copy is readable before anything is written
            pass

    def bring(z: zipfile.ZipFile) -> None:
        later: dict[str, Any] = {}
        for name, data in _entries(z):
            if name.startswith('days/') and isinstance(data, list):
                _merge_day(home / name, data, added)
            elif name.startswith('templates/') and isinstance(data, dict):
                target = home / name
                if not target.exists():
                    atomic_json(target, data)
                    added['templates'] += 1
            elif name in (VARIABLES, VARIABLE_STATE, 'config.json'):
                later[name] = data  # small: applied together at the end
        if isinstance(later.get(VARIABLES), dict):
            added['variables'] = _merge_variables(home, later[VARIABLES], later.get(VARIABLE_STATE))
        config = later.get('config.json')
        if isinstance(config, dict) and isinstance(config.get('settings'), dict):
            added['settings'] = _merge_settings(home, config['settings'], defaults)

    _checked(path, check)
    _checked(path, bring)
    return added


def _merge_day(target: Path, data: list[Any], added: dict[str, int]) -> None:
    if not target.exists():
        rows = [r for r in data if isinstance(r, dict) and r.get('id')]
        atomic_json(target, rows)
        added['days'] += 1
        added['recipes'] += len(rows)
        return
    try:
        current = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return  # a damaged day here is handled by the app's own recovery
    if not isinstance(current, list):
        return
    have = {r.get('id') for r in current if isinstance(r, dict)}
    extra = [r for r in data if isinstance(r, dict) and r.get('id') and r.get('id') not in have]
    if extra:
        atomic_json(target, current + extra)
        added['recipes'] += len(extra)


def _merge_variables(home: Path, incoming: dict[str, Any], rotation: Any) -> int:
    """Add the variables this computer lacks, the names she retired, and where each rotation stands."""
    path = home / VARIABLES
    try:
        current = read_json(path, {'version': 1, 'variables': []})
    except (OSError, ValueError):
        return 0
    if not isinstance(current, dict) or not isinstance(current.get('variables'), list):
        current = {'version': 1, 'variables': []}
    names = {v.get('name') for v in current['variables'] if isinstance(v, dict)}
    new = [
        v
        for v in incoming.get('variables', [])
        if isinstance(v, dict) and v.get('name') and v.get('name') not in names
    ]
    names |= {v['name'] for v in new}
    retired = [n for n in current.get('retired', []) if isinstance(n, str)]
    more = [
        n for n in incoming.get('retired', []) if isinstance(n, str) and n not in names and n not in retired
    ]
    if new or more:
        current['variables'] = current['variables'] + new
        current['retired'] = retired + more
        atomic_json(path, current)
    state_path = home / VARIABLE_STATE
    if isinstance(rotation, dict) and not state_path.exists():
        try:
            atomic_json(state_path, {k: v for k, v in rotation.items() if k in names and isinstance(v, dict)})
        except OSError:
            pass  # only where each rotation stands: it simply starts again
    return len(new)


def _merge_settings(home: Path, incoming: dict[str, Any], defaults: dict[str, Any]) -> int:
    """Take a saved setting only where this computer still has the default (keys never travel)."""
    path = home / 'config.json'
    try:
        data = read_json(path, {})
    except (OSError, ValueError):
        return 0
    if not isinstance(data, dict):
        data = {}
    settings = dict(data.get('settings', {}))
    taken = 0
    for key, value in incoming.items():
        if key in SECRET_SETTINGS or key not in defaults or key in ('backup_folder',):
            continue
        if key in FOLDER_SETTINGS and not (
            isinstance(value, str) and value and Path(value).expanduser().is_dir()
        ):
            continue  # another computer's folder: she chooses again here
        if settings.get(key, defaults[key]) == defaults[key] and value != defaults[key]:
            settings[key] = value
            taken += 1
    if taken:
        data['settings'] = settings
        data.setdefault('version', None)
        atomic_json(path, {k: v for k, v in data.items() if v is not None})
    return taken
