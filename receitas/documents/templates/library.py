"""The user's templates, one JSON file each in the ``templates`` folder."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from receitas.documents.templates.builtins import default_template, starter
from receitas.documents.templates.legacy import from_legacy
from receitas.documents.templates.schema import (
    BUILTIN_NAME,
    FOLDER,
    MAX_SHARED_FILE,
    MIGRATED_NAME,
    SHARE_MARK,
    TemplateError,
    clean_name,
    clean_template,
    is_builtin,
)
from receitas.storage.files import atomic_json, read_json, safe_filename


class TemplateLibrary:
    """User templates as JSON files. The built-in model is always listed first."""

    def __init__(self, home: Path | str) -> None:
        self.folder = Path(home) / FOLDER

    def _files(self) -> dict[str, tuple[Path, dict[str, Any]]]:
        if not self.folder.is_dir():
            return {}
        found: dict[str, tuple[Path, dict[str, Any]]] = {}
        for path in sorted(self.folder.glob('*.json')):
            try:
                data = clean_template(read_json(path, None))
            except (OSError, ValueError, TypeError, UnicodeError):
                continue  # a damaged file is skipped; the folder is never cleaned up behind the user's back
            if is_builtin(data['name']) or data['name'].casefold() in {n.casefold() for n in found}:
                continue
            found[data['name']] = (path, data)
        return found

    def names(self) -> list[str]:
        """Every template name: the built-in model first, then the user's in alphabetical order."""
        user = sorted(self._files(), key=str.casefold)
        return [BUILTIN_NAME, *user]

    def exists(self, name: str) -> bool:
        """True when a template with this name exists (letter case ignored)."""
        return is_builtin(name) or any(
            n.casefold() == clean_name(name, False).casefold() for n in self._files()
        )

    def get(self, name: str) -> dict[str, Any]:
        """A copy of the named template; raises TemplateError when there is none."""
        if is_builtin(name):
            return default_template()
        for n, (_, data) in self._files().items():
            if n.casefold() == clean_name(name, False).casefold():
                return copy.deepcopy(data)
        raise TemplateError(f'Não encontrei o modelo "{name}".')

    def resolve(self, name: str) -> dict[str, Any]:
        """The template to use for documents. Falls back to the built-in one."""
        try:
            return self.get(name)
        except TemplateError:
            return default_template()

    def unique_name(self, base: str) -> str:
        """A free name based on ``base``: "Nome", then "Nome (2)", "Nome (3)"…"""
        base = clean_name(base, False)[:54] or MIGRATED_NAME
        name, i = base, 2
        while self.exists(name):
            name = f'{base} ({i})'
            i += 1
        return name

    def _path_for(self, name: str) -> Path:
        stem = safe_filename(name)
        path, i = self.folder / f'{stem}.json', 2
        while path.exists():
            path = self.folder / f'{stem} ({i}).json'
            i += 1
        return path

    def save(self, template: dict[str, Any], old_name: str | None = None) -> dict[str, Any]:
        """Create or update a user template. Returns the cleaned template."""
        template = clean_template(template)
        name = template['name']
        if is_builtin(name):
            raise TemplateError(f'O nome "{BUILTIN_NAME}" é do modelo que vem com o programa. Escolha outro.')
        if old_name is not None and is_builtin(old_name):
            raise TemplateError('O Modelo Padrão não pode ser mudado. Use Duplicar para criar o seu.')
        files = self._files()
        current = next(
            (p for n, (p, _) in files.items() if old_name and n.casefold() == old_name.casefold()), None
        )
        clash = next((p for n, (p, _) in files.items() if n.casefold() == name.casefold()), None)
        if clash is not None and clash != current:
            raise TemplateError(f'Já existe um modelo chamado "{name}". Escolha outro nome.')
        if current is not None and (old_name or '').casefold() == name.casefold():
            path = current
        else:
            path = self._path_for(name)
        atomic_json(path, template)
        if current is not None and current != path:
            current.unlink(missing_ok=True)
        return template

    def duplicate(self, name: str, new_name: str | None = None) -> dict[str, Any]:
        """Save a copy of a template under a new (or free) name and return it."""
        data = self.get(name)
        data['name'] = new_name or self.unique_name(
            f'Cópia de {data["name"]}' if not is_builtin(name) else 'Meu modelo'
        )
        return self.save(data)

    def create_from_starter(self, key: str) -> dict[str, Any]:
        """Save a new template made from a starter and return it."""
        data = starter(key)
        data['name'] = self.unique_name(data['name'])
        return self.save(data)

    def export_to(self, name: str, path: Path) -> Path:
        """Write a template to a file she can send to someone (any template, the built-in too)."""
        data = clean_template(self.get(name))
        atomic_json(Path(path), dict(data, app=SHARE_MARK))
        return Path(path)

    def import_from(self, path: Path) -> dict[str, Any]:
        """Add a template from a shared file. Its name gets a number if it's already taken."""
        path = Path(path)
        if path.stat().st_size > MAX_SHARED_FILE:
            raise TemplateError('Este arquivo é grande demais para ser um modelo.')
        try:
            data = read_json(path, None)
        except (ValueError, UnicodeError):
            raise TemplateError('Este arquivo não é um modelo do Esquematizador.') from None
        if not isinstance(data, dict) or 'sections' not in data:
            raise TemplateError('Este arquivo não é um modelo do Esquematizador.')
        data.pop('app', None)
        name = clean_name(data.get('name'), check=False) or 'Modelo importado'
        if is_builtin(name):
            name = 'Modelo importado'
        name = re.sub(r' \(\d+\)$', '', name)  # "Elegante (2)" comes back as "Elegante (3)", not "(2) (2)"
        data['name'] = self.unique_name(name[:54])
        return self.save(data)

    def rename(self, name: str, new_name: str) -> dict[str, Any]:
        """Give a template a new name (the file follows) and return it."""
        data = self.get(name)
        data['name'] = clean_name(new_name)
        return self.save(data, old_name=name)

    def delete(self, name: str) -> None:
        """Remove a user template; the built-in model can't be deleted."""
        if is_builtin(name):
            raise TemplateError('O Modelo Padrão vem com o programa e não pode ser excluído.')
        for n, (path, _) in self._files().items():
            if n.casefold() == clean_name(name, False).casefold():
                path.unlink()
                return
        raise TemplateError(f'Não encontrei o modelo "{name}".')

    def migrate(self, template: str | None, flags: dict[Any, Any] | None = None) -> str:
        """Store a 3.1 template if it was customized. Returns the name to use."""
        data = from_legacy(template, flags)
        if data is None:
            return BUILTIN_NAME
        data['name'] = self.unique_name(MIGRATED_NAME)
        return self.save(data)['name']
