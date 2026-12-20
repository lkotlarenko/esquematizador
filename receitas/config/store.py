"""One user-managed configuration file, stored in the OS user-data folder.

The end user never edits this file by hand: the setup wizard and the Settings
window read and write it. ``config.example.json`` in the repository documents
the structure with placeholders only.

Layout::

    {"version": 1, "settings": {...}, "keys": {"YOUTUBE_API_KEY": "", "GROQ_API_KEY": ""}}

Older installations kept ``settings.json`` and ``keys.env`` (and sometimes a
``.env`` next to the program). They are migrated once, automatically, and the
old files are renamed with a ``.migrado`` suffix instead of being deleted."""

from __future__ import annotations

import base64
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from receitas.config.defaults import DEFAULTS
from receitas.config.schema import clean_settings, legacy_template
from receitas.documents.templates import BUILTIN_NAME, TemplateLibrary
from receitas.domain.models import DEFAULT_SECOND, OLD_DEFAULT_SECOND, QWEN_DEFAULT_SECOND
from receitas.storage.files import atomic_json
from receitas.storage.recovery import load_recoverable
from receitas.system import secrets

CONFIG_VERSION = 5


CONFIG_NAME = 'config.json'


APP_FOLDER = 'EsquematizadorReceitas'


KEY_NAMES = ('YOUTUBE_API_KEY', 'GROQ_API_KEY')


LEGACY_SETTINGS = 'settings.json'


LEGACY_KEYS = 'keys.env'


def app_home() -> Path:
    """Per-user data folder. ``ESQUEMATIZADOR_HOME`` overrides it for development and tests."""
    override = os.environ.get('ESQUEMATIZADOR_HOME')
    if override:
        return Path(override).expanduser()
    return Path(os.environ.get('APPDATA') or Path.home() / '.config') / APP_FOLDER


def clean_keys(data: Any) -> dict[str, str]:
    """The saved API keys, normalised; raises ValueError when the stored value is not a mapping."""
    if not isinstance(data, dict):
        raise ValueError('Códigos de acesso ilegíveis')
    keys = {}
    for name in KEY_NAMES:
        value = data.get(name, '')
        if not isinstance(value, str):
            raise ValueError('Código de acesso ilegível')
        keys[name] = value.strip()
    return keys


def clean_config(data: Any, problems: list[str] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate a loaded ``config.json`` (and migrate older versions): ``(settings, keys)``.

    Settings with invalid values go back to their defaults and are named in ``problems``.
    """
    if not isinstance(data, dict) or not isinstance(data.get('settings', {}), dict):
        raise ValueError('Configuração inválida')
    version = data.get('version', CONFIG_VERSION)
    if type(version) is not int or version > CONFIG_VERSION:
        raise ValueError('Versão de configuração desconhecida')
    settings = dict(data.get('settings', {}))
    chosen = settings.get('cleanup_model_chosen')
    if version < 4 and settings.get('cleanup_model') == OLD_DEFAULT_SECOND and not chosen:
        settings['cleanup_model'] = DEFAULT_SECOND  # 3.x saved its default like any choice
    if version < 5 and settings.get('cleanup_model') == QWEN_DEFAULT_SECOND and not chosen:
        # 3.4 made Qwen the default for everything; on the free plan it is slow for written
        # descriptions, so those go back to GPT-OSS 20B (speech still uses Qwen).
        settings['cleanup_model'] = DEFAULT_SECOND
    if version < 2 and settings.get('theme') == 'light':
        # Version 1 always stored the then-default "light"; follow the computer from now on.
        settings['theme'] = 'auto'
    keys = clean_keys(data.get('keys', {}))
    protected = data.get('protected_keys')
    if isinstance(protected, str) and protected:
        opened = open_keys(protected)
        if opened is None:
            if problems is not None:
                problems.append('keys')  # from another computer or user: asked again calmly
        else:
            keys.update({k: v for k, v in opened.items() if v})
    return clean_settings(settings, problems=problems), keys


def seal_keys(keys: dict[str, str]) -> str | None:
    """The keys encrypted for this Windows user (text for config.json), or None elsewhere."""
    if not secrets.available() or not any(keys.values()):
        return None
    sealed = secrets.protect(json.dumps(keys).encode('utf-8'))
    return base64.b64encode(sealed).decode('ascii') if sealed else None


def open_keys(text: str) -> dict[str, str] | None:
    """Keys from ``seal_keys``; None when they can't be opened here (another computer or user)."""
    try:
        opened = secrets.unprotect(base64.b64decode(text, validate=True))
        return clean_keys(json.loads(opened.decode('utf-8'))) if opened else None
    except (ValueError, UnicodeError, TypeError):
        return None


def read_env_file(path: str | Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader for legacy key files (no shell expansion)."""
    values: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError):
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        name, value = line.split('=', 1)
        name = name.strip().removeprefix('export ').strip()
        if name in KEY_NAMES:
            values[name] = value.strip().strip('"').strip("'")
    return values


def legacy_env_files(home: str | Path) -> list[Path]:
    """Old versions also read a ``.env`` beside the program; only used during migration."""
    candidates = [Path(home) / LEGACY_KEYS]
    for base in {Path.cwd(), Path(sys.argv[0]).resolve().parent}:
        candidates.insert(0, base / '.env')
    return candidates


SETTING_LABELS = {
    'keys': 'os códigos de acesso do YouTube e da Groq (cole de novo em Configurações → Códigos de acesso)',
    'output': 'pasta dos documentos',
    'model': 'inteligência artificial escolhida',
    'cleanup_model': 'modelo revisor',
    'prompt': 'instruções da leitura',
    'active_template': 'modelo do documento',
    'theme': 'tema',
    'drive_mode': 'Google Drive',
    'effort': 'velocidade',
    'author': 'nome no crédito',
    'social_handle': 'perfil de divulgação',
}


def report_problems(problems: list[str], notices: list[str]) -> None:
    """One calm notice naming the settings that went back to their defaults."""
    if problems:
        names = ', '.join(dict.fromkeys(SETTING_LABELS.get(k, k) for k in problems))
        notices.append(
            f'Alguns ajustes estavam com valores inválidos e voltaram ao padrão: {names}. '
            'Confira em Configurações; o restante foi mantido.'
        )


class ConfigStore:
    """The one configuration file (settings and keys) in the user-data folder, plus its migrations."""

    def __init__(self, home: str | Path) -> None:
        self.home = Path(home)
        self.path = self.home / CONFIG_NAME
        # Protected keys that Windows wouldn't open this time (a slow login, a profile hiccup). They
        # are written back untouched on every save, and tried again at the next start, until she
        # pastes new keys; 3.12 dropped them on the first save after such a hiccup.
        self.unopened_keys: str | None = None

    def exists(self) -> bool:
        """True when there is a configuration to load (current or from an older version)."""
        return (
            self.path.exists() or (self.home / LEGACY_SETTINGS).exists() or (self.home / LEGACY_KEYS).exists()
        )

    def load(self, notices: list[str]) -> tuple[dict[str, Any], dict[str, Any], bool]:
        """Return ``(settings, keys, migrated)``. Missing config means defaults; nothing is written."""
        problems: list[str] = []
        raw: dict[str, Any] = {}
        if self.path.exists():

            def validate(data: Any) -> tuple[dict[str, Any], dict[str, Any]]:
                result = clean_config(data, problems)
                raw.update(data)
                return result

            result: tuple[dict[str, Any], dict[str, Any]] | None = load_recoverable(
                self.path, None, validate, notices
            )
            report_problems(problems, notices)
            if result is None:
                return dict(DEFAULTS), clean_keys({}), False
            settings, keys = result
            locked = raw.get('protected_keys')
            self.unopened_keys = locked if 'keys' in problems and isinstance(locked, str) and locked else None
            version = raw.get('version', CONFIG_VERSION)
            plain_keys = (
                any(v for v in (raw.get('keys') or {}).values())
                if isinstance(raw.get('keys'), dict)
                else False
            )
            if plain_keys and secrets.available() and version >= CONFIG_VERSION:
                try:
                    self.save(settings, keys)  # keys saved before 3.12 become protected
                except OSError:
                    pass
            if version < CONFIG_VERSION:
                if version < 3:
                    self.migrate_template(raw.get('settings', {}), settings, notices)
                try:
                    self.save(settings, keys)
                except OSError:
                    notices.append(
                        'Não foi possível atualizar o arquivo de configuração. Confira o espaço em disco e as permissões da pasta de dados.'
                    )
            return settings, keys, False
        legacy_settings = self.home / LEGACY_SETTINGS
        legacy_keys = self.home / LEGACY_KEYS
        if not (legacy_settings.exists() or legacy_keys.exists()):
            return dict(DEFAULTS), clean_keys({}), False

        def validate_legacy(data: Any) -> dict[str, Any]:
            result = clean_settings(data, legacy=True, problems=problems)
            raw.update(data)
            return result

        loaded: dict[str, Any] | None = load_recoverable(legacy_settings, None, validate_legacy, notices)
        report_problems(problems, notices)
        settings = loaded if loaded is not None else clean_settings({}, legacy=True)
        self.migrate_template(raw, settings, notices, legacy=True)
        keys = {}
        for path in legacy_env_files(self.home):
            keys.update({k: v for k, v in read_env_file(path).items() if v})
        keys = clean_keys(keys)
        try:
            self.save(settings, keys)
        except OSError:
            notices.append(
                'Não foi possível atualizar o arquivo de configuração. Confira o espaço em disco e as permissões da pasta de dados.'
            )
            return settings, keys, True
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        for path in (legacy_settings, legacy_keys):
            if path.exists():
                try:
                    path.rename(path.with_name(f'{path.name}.migrado-{stamp}'))
                except OSError:
                    pass
        return settings, keys, True

    def migrate_template(
        self, raw: dict[str, Any], settings: dict[str, Any], notices: list[str], legacy: bool = False
    ) -> None:
        """3.1 kept one text template in the settings; 3.2 keeps templates as files.

        An untouched default becomes "Modelo Padrão". Anything customized is saved as
        "Meu modelo", which makes exactly the same documents, and is selected.
        """
        text, flags = legacy_template(raw, legacy=legacy)
        try:
            settings['active_template'] = TemplateLibrary(self.home).migrate(text, flags)
        except (OSError, ValueError):
            settings['active_template'] = BUILTIN_NAME
            notices.append(
                'Não consegui guardar o seu modelo de documento antigo, então vou usar o Modelo Padrão. '
                'Confira em Configurações → Documentos.'
            )

    def save(self, settings: dict[str, Any], keys: dict[str, Any]) -> None:
        """Atomic write. The file holds API keys, so it is private to the user on POSIX."""
        keys = clean_keys(keys)
        data: dict[str, Any] = {'version': CONFIG_VERSION, 'settings': settings, 'keys': keys}
        sealed = seal_keys(keys)
        if sealed:  # Windows: only her account on this computer can read them back
            data['keys'] = clean_keys({})
            data['protected_keys'] = sealed
        if any(keys.values()):
            self.unopened_keys = None  # she pasted keys again: those replace the locked ones
        elif self.unopened_keys:
            data['protected_keys'] = self.unopened_keys  # kept for the next start
        atomic_json(self.path, data)
        if os.name != 'nt':
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
