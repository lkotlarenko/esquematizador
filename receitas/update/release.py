"""Find the newest published release and its plain-Portuguese notes."""

import re
from dataclasses import dataclass

import requests

from receitas.errors import AppError
from receitas.update import ASSET_PREFIX, CHECKSUMS_ASSET, LATEST_RELEASE_API, RELEASES_PAGE
from receitas.update.version import parse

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
    assets = {a.get('name'): a for a in data.get('assets', []) if isinstance(a, dict)}
    name = f'{ASSET_PREFIX}{version}.zip'
    if name not in assets or CHECKSUMS_ASSET not in assets:
        return None
    asset = assets[name]
    url = asset.get('browser_download_url', '')
    sums = assets[CHECKSUMS_ASSET].get('browser_download_url', '')
    if not url.startswith('https://') or not sums.startswith('https://'):
        return None
    return Release(
        version=version,
        notes=notes_from_body(data.get('body', '')),
        asset_name=name,
        asset_url=url,
        asset_size=int(asset.get('size') or 0),
        checksums_url=sums,
        page_url=str(data.get('html_url') or RELEASES_PAGE),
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
