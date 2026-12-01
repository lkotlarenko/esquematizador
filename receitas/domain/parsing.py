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


def video_id(url: str) -> str | None:
    """The 11-character YouTube id in a link (any common form), or None."""
    if not re.match(r'https?://', url, re.I):
        url = 'https://' + url
    try:
        p = urlparse(url.rstrip('.,;!?'))
        if p.scheme.lower() not in ('http', 'https') or p.username or p.password:
            return None
        host = (p.hostname or '').lower()
        parts = p.path.strip('/').split('/')
        if host in ('youtu.be', 'www.youtu.be'):
            v = parts[0]
        elif host in (
            'youtube.com',
            'www.youtube.com',
            'm.youtube.com',
            'music.youtube.com',
            'youtube-nocookie.com',
            'www.youtube-nocookie.com',
        ):
            v = (
                parse_qs(p.query).get('v', [''])[0]
                if p.path == '/watch'
                else parts[1]
                if len(parts) > 1 and parts[0] in ('shorts', 'live', 'embed', 'v')
                else ''
            )
        else:
            return None
        return v if ID_RE.fullmatch(v) else None
    except (ValueError, IndexError):
        return None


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
                    'transcript': '',
                    'issues': [],
                    'document_dirty': False,
                    'remote_update_required': False,
                    'error_kind': '',
                    'error_detail': '',
                }
            )
    return out, duplicates
