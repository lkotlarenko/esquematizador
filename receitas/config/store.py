"""One user-managed configuration file, stored in the OS user-data folder.

The end user never edits this file by hand: the setup wizard and the Settings
window read and write it. ``config.example.json`` in the repository documents
the structure with placeholders only.

Layout::

    {"version": 1, "settings": {...}, "keys": {"YOUTUBE_API_KEY": "", "GROQ_API_KEY": ""}}

Older installations kept ``settings.json`` and ``keys.env`` (and sometimes a
``.env`` next to the program). They are migrated once, automatically, and the
old files are renamed with a ``.migrado`` suffix instead of being deleted."""

import os
import sys
from datetime import datetime
from pathlib import Path

from receitas.config.defaults import DEFAULTS
from receitas.config.schema import clean_settings
from receitas.storage.files import atomic_json
from receitas.storage.recovery import load_recoverable

CONFIG_VERSION = 2


CONFIG_NAME = 'config.json'


APP_FOLDER = 'EsquematizadorReceitas'


KEY_NAMES = ('YOUTUBE_API_KEY', 'GROQ_API_KEY')


LEGACY_SETTINGS = 'settings.json'


LEGACY_KEYS = 'keys.env'


def app_home():
    """Per-user data folder. ``ESQUEMATIZADOR_HOME`` overrides it for development and tests."""
    override = os.environ.get('ESQUEMATIZADOR_HOME')
    if override:
        return Path(override).expanduser()
    return Path(os.environ.get('APPDATA') or Path.home() / '.config') / APP_FOLDER


def clean_keys(data):
    if not isinstance(data, dict):
        raise ValueError('Chaves inválidas')
    keys = {}
    for name in KEY_NAMES:
        value = data.get(name, '')
        if not isinstance(value, str):
            raise ValueError('Chave inválida')
        keys[name] = value.strip()
    return keys


def clean_config(data, problems=None):
    if not isinstance(data, dict) or not isinstance(data.get('settings', {}), dict):
        raise ValueError('Configuração inválida')
    version = data.get('version', CONFIG_VERSION)
    if type(version) is not int or version > CONFIG_VERSION:
        raise ValueError('Versão de configuração desconhecida')
    settings = dict(data.get('settings', {}))
    if version < 2 and settings.get('theme') == 'light':
        # Version 1 always stored the then-default "light"; follow the computer from now on.
        settings['theme'] = 'auto'
    return clean_settings(settings, problems=problems), clean_keys(data.get('keys', {}))


def read_env_file(path):
    """Minimal KEY=VALUE reader for legacy key files (no shell expansion)."""
    values = {}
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


def legacy_env_files(home):
    """Old versions also read a ``.env`` beside the program; only used during migration."""
    candidates = [Path(home) / LEGACY_KEYS]
    for base in {Path.cwd(), Path(sys.argv[0]).resolve().parent}:
        candidates.insert(0, base / '.env')
    return candidates


SETTING_LABELS = {
    'output': 'pasta dos documentos',
    'model': 'modelo de IA',
    'cleanup_model': 'modelo revisor',
    'prompt': 'instruções da IA',
    'template': 'modelo do documento',
    'theme': 'tema',
    'drive_mode': 'Google Drive',
    'effort': 'velocidade',
    'author': 'nome no crédito',
    'social_handle': 'perfil de divulgação',
}


def report_problems(problems, notices):
    if problems:
        names = ', '.join(dict.fromkeys(SETTING_LABELS.get(k, k) for k in problems))
        notices.append(
            f'Alguns ajustes estavam com valores inválidos e voltaram ao padrão: {names}. '
            'Confira em Configurações; o restante foi mantido.'
        )


class ConfigStore:
    def __init__(self, home):
        self.home = Path(home)
        self.path = self.home / CONFIG_NAME

    def exists(self):
        return (
            self.path.exists() or (self.home / LEGACY_SETTINGS).exists() or (self.home / LEGACY_KEYS).exists()
        )

    def load(self, notices):
        """Return ``(settings, keys, migrated)``. Missing config means defaults; nothing is written."""
        problems = []
        if self.path.exists():
            result = load_recoverable(self.path, None, lambda d: clean_config(d, problems), notices)
            report_problems(problems, notices)
            if result is not None:
                return result[0], result[1], False
            return dict(DEFAULTS), clean_keys({}), False
        legacy_settings = self.home / LEGACY_SETTINGS
        legacy_keys = self.home / LEGACY_KEYS
        if not (legacy_settings.exists() or legacy_keys.exists()):
            return dict(DEFAULTS), clean_keys({}), False
        settings = load_recoverable(
            legacy_settings, None, lambda d: clean_settings(d, legacy=True, problems=problems), notices
        )
        report_problems(problems, notices)
        if settings is None:
            settings = clean_settings({}, legacy=True)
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

    def save(self, settings, keys):
        """Atomic write. The file holds API keys, so it is private to the user on POSIX."""
        atomic_json(self.path, {'version': CONFIG_VERSION, 'settings': settings, 'keys': clean_keys(keys)})
        if os.name != 'nt':
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
