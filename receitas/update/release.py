"""Find the newest published release and its plain-Portuguese notes."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from receitas.errors import AppError
from receitas.update import CHECKSUMS_ASSET, LATEST_RELEASE_API, RELEASES_PAGE, user_agent
from receitas.update.version import parse

NATIVE_ASSETS = {
    'windows': 'Esquematizador-Instalador-Windows.exe',
    'macos': 'Esquematizador-Instalador-macOS.dmg',
    'appimage': 'Esquematizador-Linux.AppImage',
}

# Release bodies start with the Portuguese notes; the technical list comes after this line.
TECHNICAL_MARKER = re.compile(r'^\s*(-{3,}|<!--\s*technical\s*-->)\s*$', re.M)


@dataclass(frozen=True)
class Release:
    """One published release: version, notes in Portuguese, checksum file and downloads."""

    version: str
    notes: str
    checksums_url: str
    page_url: str
    # Every downloadable file of the release: name -> (url, size).
    assets: dict[str, tuple[str, int]] = field(default_factory=dict)

    def asset_for(self, kind: str) -> tuple[str, str, int] | None:
        """(name, url, size) of the download that matches how the app was installed, or None."""
        name = NATIVE_ASSETS.get(kind)
        if name is not None and name in self.assets:
            url, size = self.assets[name]
            return name, url, size
        return None


def notes_from_body(body: str) -> str:
    """The friendly part of the release text, without Markdown symbols."""
    text = TECHNICAL_MARKER.split(body or '', maxsplit=1)[0]
    lines = []
    for line in text.strip().splitlines():
        line = re.sub(r'^\s*#{1,6}\s*', '', line)
        line = re.sub(r'^\s*[-*]\s+', '• ', line)
        line = line.replace('**', '').replace('__', '').replace('`', '')
        line = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'\1', line)
        line = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', line)
        lines.append(line.rstrip())
    return '\n'.join(lines).strip() or 'Melhorias e correções.'


def release_from_json(data: dict[str, Any]) -> Release | None:
    """Validate the GitHub answer; returns None when there is no usable build."""
    if not isinstance(data, dict) or data.get('draft') or data.get('prerelease'):
        return None
    tag = str(data.get('tag_name', ''))
    try:
        parse(tag)
    except ValueError:
        return None
    version = tag.lstrip('v')
    downloads = {}
    for asset in data.get('assets', []):
        if not isinstance(asset, dict):
            continue
        url = str(asset.get('browser_download_url', ''))
        if asset.get('name') and url.startswith('https://'):
            downloads[asset['name']] = (url, int(asset.get('size') or 0))
    if CHECKSUMS_ASSET not in downloads:
        return None
    if not any(name in downloads for name in NATIVE_ASSETS.values()):
        return None
    return Release(
        version=version,
        notes=notes_from_body(data.get('body', '')),
        checksums_url=downloads[CHECKSUMS_ASSET][0],
        page_url=str(data.get('html_url') or RELEASES_PAGE),
        assets=downloads,
    )


def latest_release(timeout: tuple[int, int] = (5, 10)) -> Release | None:
    """Ask GitHub for the latest release. Raises AppError with a friendly kind on failure."""
    import requests

    try:
        response = requests.get(
            LATEST_RELEASE_API,
            headers={'Accept': 'application/vnd.github+json', 'User-Agent': user_agent()},
            timeout=timeout,
        )
    except requests.Timeout:
        raise AppError('slow', detail='release check timed out') from None
    except requests.RequestException as exc:
        raise AppError('offline', detail=f'release check: {type(exc).__name__}') from None
    if response.status_code == 404:
        return None  # nothing published yet
    if not response.ok:
        raise AppError('service_down', detail=f'release check status {response.status_code}')
    try:
        return release_from_json(response.json())
    except ValueError:
        raise AppError('bad_response', detail='release check body') from None


def __getattr__(name: str) -> Any:
    """``module.requests`` still works (tests reach it so); the library itself loads lazily."""
    if name == 'requests':
        import requests

        return requests
    raise AttributeError(name)
