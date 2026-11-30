"""Find the newest published release and its plain-Portuguese notes."""

import re
from dataclasses import dataclass, field

import requests

from receitas.errors import AppError
from receitas.update import ASSET_PREFIX, CHECKSUMS_ASSET, LATEST_RELEASE_API, RELEASES_PAGE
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
    version: str
    notes: str
    asset_name: str
    asset_url: str
    asset_size: int
    checksums_url: str
    page_url: str
    # Every downloadable file of the release: name -> (url, size).
    assets: dict = field(default_factory=dict)

    def asset_for(self, kind):
        """(name, url, size) of the download that matches how the app was installed, or None."""
        if kind == 'pyz':
            if self.asset_name and self.asset_url:
                return self.asset_name, self.asset_url, self.asset_size
            return None
        name = NATIVE_ASSETS.get(kind)
        if name in self.assets:
            url, size = self.assets[name]
            return name, url, size
        return None


def notes_from_body(body):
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


def release_from_json(data):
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
    legacy = f'{ASSET_PREFIX}{version}.zip'
    zip_url, zip_size = downloads.get(legacy, ('', 0))
    if not zip_url and not any(name in downloads for name in NATIVE_ASSETS.values()):
        return None
    return Release(
        version=version,
        notes=notes_from_body(data.get('body', '')),
        asset_name=legacy if zip_url else '',
        asset_url=zip_url,
        asset_size=zip_size,
        checksums_url=downloads[CHECKSUMS_ASSET][0],
        page_url=str(data.get('html_url') or RELEASES_PAGE),
        assets=downloads,
    )


def latest_release(timeout=(5, 10)):
    """Ask GitHub for the latest release. Raises AppError with a friendly kind on failure."""
    try:
        response = requests.get(
            LATEST_RELEASE_API,
            headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'esquematizador-updater'},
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
