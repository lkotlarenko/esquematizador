"""Cópia de segurança: a weekly copy of her things, and 'Trazer minhas coisas de volta'.

Once a week (in the background, at start-up) the app writes one ``.zip`` file with:

* her settings (``config.json`` **without** the YouTube and Groq keys, which stay only on this
  computer, and without the Google Drive sign-in);
* every day's recipes (``days/``), her templates (``templates/``) and Minhas variáveis.

The copy goes to the folder she chose, or else into the Google Drive folder (so it also reaches
the internet), or else next to her documents. The newest ``KEEP`` copies are kept.

Restoring never replaces anything already on this computer: settings are taken only where they
are still the defaults, missing days, templates and variables are added, and a day that exists
in both places gets the recipes it was missing.
"""

from __future__ import annotations

import json
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from receitas.storage.files import atomic_json, read_json

FOLDER_NAME = 'Cópias do Esquematizador'
PREFIX = 'Esquematizador-copia-'
MANIFEST = 'esquematizador-copia.json'
STATE = 'copia.json'
KEEP = 4
EVERY_DAYS = 7
MAX_FILE = 20 * 1024 * 1024  # a single entry larger than this is not one of ours
SECRET_SETTINGS = ('oauth_file',)
FOLDER_SETTINGS = ('output', 'sync_path')  # taken only when that folder exists on this computer


class BackupError(Exception):
    """A file that isn't one of our copies (or is damaged). The message is plain Portuguese."""


def destination(settings: dict[str, Any]) -> Path:
    """Where copies go: her chosen folder, the Google Drive folder, or next to her documents."""
    chosen = str(settings.get('backup_folder') or '').strip()
    if chosen:
        return Path(chosen).expanduser()
    sync = str(settings.get('sync_path') or '').strip()
    if settings.get('drive_mode') == 'sync' and sync and Path(sync).expanduser().is_dir():
        return Path(sync).expanduser() / FOLDER_NAME
    return Path(str(settings.get('output') or Path.home() / 'Receitas')).expanduser() / FOLDER_NAME


def due(home: str | Path, today: date | None = None) -> bool:
    """True when the last copy is a week old (or there was none)."""
    try:
        last = date.fromisoformat(str(read_json(Path(home) / STATE, {}).get('last', '')))
    except (OSError, ValueError, AttributeError):
        return True
    return ((today or date.today()) - last).days >= EVERY_DAYS


def _safe_config(home: Path) -> dict[str, Any]:
    try:
        data = read_json(home / 'config.json', {})
    except (OSError, ValueError):
        data = {}
    settings = dict(data.get('settings', {})) if isinstance(data, dict) else {}
    for key in SECRET_SETTINGS:
        settings.pop(key, None)
    return {'version': data.get('version') if isinstance(data, dict) else None, 'settings': settings}


def _members(home: Path) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for folder in ('days', 'templates'):
        base = home / folder
        if base.is_dir():
            found += [(p, f'{folder}/{p.name}') for p in sorted(base.glob('*.json')) if p.is_file()]
    if (home / 'variables.json').is_file():
        found.append((home / 'variables.json', 'variables.json'))
    return found


def make_backup(home: str | Path, settings: dict[str, Any], today: date | None = None) -> Path:
    """Write a copy now; returns its path. Old copies beyond ``KEEP`` are removed."""
    home = Path(home)
    target = destination(settings)
    target.mkdir(parents=True, exist_ok=True)
    day = today or date.today()
    path = target / f'{PREFIX}{day.isoformat()}.zip'
    partial = path.with_suffix('.zip.part')
    with zipfile.ZipFile(partial, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(MANIFEST, json.dumps({'version': 1, 'made': datetime.now().isoformat(timespec='seconds')}))
        z.writestr('config.json', json.dumps(_safe_config(home), ensure_ascii=False, indent=2))
        for source, name in _members(home):
            z.write(source, name)
    partial.replace(path)
    atomic_json(home / STATE, {'last': day.isoformat(), 'where': str(path)})
    for old in sorted(target.glob(f'{PREFIX}*.zip'))[:-KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return path


def latest(settings: dict[str, Any]) -> Path | None:
    """The newest copy in the usual place, if any (to suggest when restoring)."""
    try:
        copies = sorted(destination(settings).glob(f'{PREFIX}*.zip'))
    except OSError:
        return None
    return copies[-1] if copies else None


def _allowed(name: str) -> bool:
    parts = name.split('/')
    if name in ('config.json', 'variables.json', MANIFEST):
        return True
    return (
        len(parts) == 2
        and parts[0] in ('days', 'templates')
        and parts[1].endswith('.json')
        and '..' not in parts[1]
        and '\\' not in parts[1]
        and not parts[1].startswith('.')
    )


def read_backup(path: str | Path) -> dict[str, Any]:
    """Everything in a copy, checked: ``{name: parsed JSON}``. Raises ``BackupError``."""
    try:
        with zipfile.ZipFile(path) as z:
            if MANIFEST not in z.namelist():
                raise BackupError('Este arquivo não é uma cópia do Esquematizador.')
            contents: dict[str, Any] = {}
            for info in z.infolist():
                if info.is_dir() or not _allowed(info.filename) or info.file_size > MAX_FILE:
                    continue
                contents[info.filename] = json.loads(z.read(info).decode('utf-8'))
            return contents
    except (zipfile.BadZipFile, OSError, ValueError, UnicodeError) as exc:
        if isinstance(exc, BackupError):
            raise
        raise BackupError('Não consegui abrir este arquivo de cópia. Ele pode estar incompleto.') from None


def restore_backup(home: str | Path, path: str | Path, defaults: dict[str, Any]) -> dict[str, int]:
    """Bring a copy's contents in without replacing anything. Returns what was added."""
    home = Path(home)
    contents = read_backup(path)
    added = {'days': 0, 'recipes': 0, 'templates': 0, 'variables': 0, 'settings': 0}
    for name, data in contents.items():
        if name.startswith('days/') and isinstance(data, list):
            target = home / name
            if not target.exists():
                atomic_json(target, data)
                added['days'] += 1
                added['recipes'] += len(data)
                continue
            try:
                current = json.loads(target.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue  # a damaged day here is handled by the app's own recovery
            if not isinstance(current, list):
                continue
            have = {r.get('id') for r in current if isinstance(r, dict)}
            extra = [r for r in data if isinstance(r, dict) and r.get('id') and r.get('id') not in have]
            if extra:
                atomic_json(target, current + extra)
                added['recipes'] += len(extra)
        elif name.startswith('templates/') and isinstance(data, dict):
            target = home / name
            if not target.exists():
                atomic_json(target, data)
                added['templates'] += 1
    variables = contents.get('variables.json')
    if isinstance(variables, dict):
        added['variables'] = _merge_variables(home, variables)
    config = contents.get('config.json')
    if isinstance(config, dict) and isinstance(config.get('settings'), dict):
        added['settings'] = _merge_settings(home, config['settings'], defaults)
    return added


def _merge_variables(home: Path, incoming: dict[str, Any]) -> int:
    path = home / 'variables.json'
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
    if new:
        current['variables'] = current['variables'] + new
        atomic_json(path, current)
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
