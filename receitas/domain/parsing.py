"""Find YouTube video links (and optional recipe names) in pasted e-mail text."""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

# Links with https://, and YouTube links pasted without it (www.youtube.com/…, youtu.be/…),
# which e-mails often show when copied as plain text.
URL_RE = re.compile(
    r'(?:https?://|(?<![\w.@/-])(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be)/)[^\s<>"\]\[()]+',
    re.I,
)


ID_RE = re.compile(r'[A-Za-z0-9_-]{11}\Z')
SHORT_HOSTS = ('youtu.be', 'www.youtu.be')
YOUTUBE_HOSTS = (
    'youtube.com',
    'www.youtube.com',
    'm.youtube.com',
    'music.youtube.com',
    'youtube-nocookie.com',
    'www.youtube-nocookie.com',
)


def _parts(url: str) -> Any:
    if not re.match(r'https?://', url, re.I):
        url = 'https://' + url
    return urlparse(url.rstrip('.,;!?'))


def _inner(p: Any) -> str:
    """The real link inside a wrapped one (e-mail safety links, Google redirects), or ''."""
    host = (p.hostname or '').lower()
    query = parse_qs(p.query)
    if (
        host == 'google.com' or host.endswith('.google.com') or '.google.com.' in f'.{host}.'
    ) and p.path == '/url':
        keys: tuple[str, ...] = ('q', 'url')
    elif host.endswith('safelinks.protection.outlook.com'):
        keys = ('url',)
    elif host in YOUTUBE_HOSTS and p.path == '/attribution_link':
        keys = ('u',)
    elif host == 'consent.youtube.com':
        keys = ('continue',)
    elif host in ('l.facebook.com', 'lm.facebook.com', 'l.instagram.com'):
        keys = ('u',)
    else:
        return ''
    inner = next((query[k][0] for k in keys if query.get(k)), '')
    return 'https://www.youtube.com' + inner if inner.startswith('/') else inner


def unwrap(url: str) -> str:
    """The link itself, without the wrappers e-mail programs put around links (up to 3 deep)."""
    for _ in range(3):
        try:
            inner = _inner(_parts(url))
        except ValueError:
            break
        if not inner:
            break
        url = inner
    return url


def video_id(url: str) -> str | None:
    """The 11-character YouTube id in a link (any common form, also wrapped by e-mail), or None."""
    try:
        p = _parts(unwrap(url))
        if p.scheme.lower() not in ('http', 'https') or p.username or p.password:
            return None
        host = (p.hostname or '').lower()
        parts = p.path.strip('/').split('/')
        if host in SHORT_HOSTS:
            v = re.split(r'[&?#]', parts[0])[0]  # 'youtu.be/ID&t=30' as some apps write it
        elif host in YOUTUBE_HOSTS:
            v = (
                parse_qs(p.query).get('v', [''])[0]
                if p.path.rstrip('/') == '/watch'
                else parts[1]
                if len(parts) > 1 and parts[0] in ('shorts', 'live', 'embed', 'v')
                else ''
            )
        else:
            return None
        return v if ID_RE.fullmatch(v) else None
    except (ValueError, IndexError):
        return None


def not_a_video(url: str) -> str | None:
    """For a YouTube link that isn't of one video: ``'playlist' | 'clip' | 'channel' | 'other'``."""
    if video_id(url):
        return None
    try:
        p = _parts(unwrap(url))
    except ValueError:
        return None
    host = (p.hostname or '').lower()
    if host not in YOUTUBE_HOSTS + SHORT_HOSTS:
        return None  # other sites in the e-mail (a store, an unsubscribe link…) are simply not recipes
    path = p.path.lower()
    if path.startswith('/playlist') or 'list' in parse_qs(p.query):
        return 'playlist'
    if path.startswith('/clip'):
        return 'clip'
    if path.startswith(('/@', '/channel', '/c/', '/user')):
        return 'channel'
    return 'other'


def left_out(text: str) -> list[tuple[str, str]]:
    """YouTube links in the text that can't be added (a playlist, a clip…): ``[(link, kind)]``."""
    found: list[tuple[str, str]] = []
    for line in html.unescape(text).splitlines():
        for m in URL_RE.finditer(line):
            kind = not_a_video(m.group())
            if kind and m.group() not in [f for f, _ in found]:
                found.append((m.group(), kind))
    return found


def parse_email(text: str) -> tuple[Any, ...]:
    """Find the recipe links in pasted e-mail text: ``(rows, duplicates)``, one row per video."""
    out = []
    seen = set()
    duplicates = 0
    for line in html.unescape(text).splitlines():
        matches = list(URL_RE.finditer(line))
        for i, m in enumerate(matches):
            vid = video_id(m.group())
            if not vid:
                continue
            if vid in seen:
                duplicates += 1
                continue
            seen.add(vid)
            tail = line[m.end() : matches[i + 1].start() if i + 1 < len(matches) else len(line)].strip(
                ' \t-–—:'
            )
            title = ''
            if tail.startswith('('):
                # Keep nested parentheses rather than truncating a recipe name.
                depth = 0
                for j, ch in enumerate(tail):
                    if ch == '(':
                        depth += 1
                    elif ch == ')':
                        depth -= 1
                        if depth == 0:
                            title = tail[1:j].strip()
                            break
            elif tail:
                title = tail.strip()
            out.append(
                {
                    'id': vid,
                    'name': title,
                    'status': 'pending',
                    'description': '',
                    'channel': '',
                    'video_title': '',
                    'ingredients': '',
                    'evidence': [],
                    'note': '',
                    'file': '',
                    'uploaded': '',
                    'approved': False,
                    'export_warning': False,
                    'extraction_status': 'pending',
                    'source_kind': 'description',
                    'list_source': '',
                    'transcript': '',
                    'issues': [],
                    'document_dirty': False,
                    'remote_update_required': False,
                    'error_kind': '',
                    'error_detail': '',
                }
            )
    return out, duplicates
