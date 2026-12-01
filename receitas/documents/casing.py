"""Letter case for template sections and for pieces of text wrapped in case tags.

Modes (stored in the section style as ``case``)::

    original  Como veio                         unchanged
    upper     TUDO MAIÚSCULO
    lower     tudo minúsculo
    sentence  Primeira letra maiúscula          lower-case, then the first letter upper-case
    first     Primeira letra sempre maiúscula   first letter upper-case, the rest as it came

Wrapping tags change just a piece of a line, overriding the section::

    {MAIÚSCULAS}…{/MAIÚSCULAS}  {minúsculas}…{/minúsculas}
    {Primeira maiúscula}…{/Primeira maiúscula}  {Sempre maiúscula}…{/Sempre maiúscula}

Tag names ignore accents and upper/lower case. Tags don't nest (a new one closes the
previous) and never cross lines (one left open lasts until the end of its line).
"""

from __future__ import annotations

import re
from typing import Any

from receitas.domain.text import plain

CASES = (
    ('original', 'Como veio'),
    ('upper', 'TUDO MAIÚSCULO'),
    ('lower', 'tudo minúsculo'),
    ('sentence', 'Primeira letra maiúscula'),
    ('first', 'Primeira letra sempre maiúscula'),
)


CASE_MODES = tuple(k for k, _ in CASES)


# Tag shown in the editor, per mode.
TAGS = {
    'upper': 'MAIÚSCULAS',
    'lower': 'minúsculas',
    'sentence': 'Primeira maiúscula',
    'first': 'Sempre maiúscula',
}


def _key(name: str) -> str:
    return ' '.join(plain(name).split())


_BY_NAME = {_key(tag): mode for mode, tag in TAGS.items()}
_BY_NAME.update({'maiusculo': 'upper', 'minusculo': 'lower', 'primeira maiuscula': 'sentence'})


TAG_RE = re.compile(r'\{(/?)([^{}\n]{3,30})\}')


def tag_mode(name: str) -> str | None:
    """The letter-case mode a ``{TAG}`` name stands for (any accepted spelling), or None."""
    return _BY_NAME.get(_key(name))


def open_tag(mode: str) -> str:
    """The opening tag for a case mode, e.g. ``{MAIÚSCULAS}``."""
    return '{' + TAGS[mode] + '}'


def close_tag(mode: str) -> str:
    """The closing tag for a case mode, e.g. ``{/MAIÚSCULAS}``."""
    return '{/' + TAGS[mode] + '}'


def strip_tags(line: str) -> str:
    """The line without its case tags (other text in braces is left alone)."""
    return TAG_RE.sub(lambda m: '' if tag_mode(m.group(2)) else m.group(), line)


def spans(line: str) -> list[tuple[str | None, str]]:
    """``[(mode or None, text), ...]`` with the case tags removed."""
    out: list[tuple[str | None, str]] = []
    mode: str | None = None
    end = 0
    for match in TAG_RE.finditer(line):
        name_mode = tag_mode(match.group(2))
        if name_mode is None:
            continue
        if match.start() > end:
            out.append((mode, line[end : match.start()]))
        mode = None if match.group(1) else name_mode
        end = match.end()
    if end < len(line):
        out.append((mode, line[end:]))
    return [(m, t) for m, t in out if t]


def problems(line: str) -> list[Any]:
    """Plain warnings for the editor (tags left open or closed without opening)."""
    notes, current = [], None
    for match in TAG_RE.finditer(line):
        mode = tag_mode(match.group(2))
        if mode is None:
            continue
        if match.group(1):
            if current != mode:
                notes.append(f'"{match.group()}" fecha algo que não foi aberto.')
            current = None
        else:
            current = mode
    if current is not None:
        notes.append(f'Faltou fechar {close_tag(current)}: vale até o fim da linha.')
    return notes


def _first_letter(text: str) -> int | None:
    """Index of the letter to capitalise, or None (line starts with a number or has no letters)."""
    for i, ch in enumerate(text):
        if ch.isalpha():
            return i
        if ch.isdigit():
            return None
    return None


def apply_case(text: str, mode: str) -> str:
    """Change the letters of one line (Python's Unicode rules handle ç, ã, é…)."""
    if mode == 'upper':
        return text.upper()
    if mode == 'lower':
        return text.lower()
    if mode in ('sentence', 'first'):
        if mode == 'sentence':
            text = text.lower()
        i = _first_letter(text)
        return text if i is None else text[:i] + text[i].upper() + text[i + 1 :]
    return text


def apply_to_pieces(pieces: list[Any], mode: str) -> list[Any]:
    """Case for a run of ``(text, protected)`` pieces read as one line.

    Protected pieces (links, the profile) are never changed; in sentence modes the first
    letter of the whole run counts, even if a protected piece comes first.
    """
    if mode not in ('upper', 'lower', 'sentence', 'first'):
        return [t for t, _ in pieces]
    if mode in ('upper', 'lower'):
        return [t if p else apply_case(t, mode) for t, p in pieces]
    texts = [t if p or mode == 'first' else t.lower() for t, p in pieces]
    for k, (text, (_, protected)) in enumerate(zip(texts, pieces, strict=True)):
        for i, ch in enumerate(text):
            if ch.isdigit():
                return texts
            if ch.isalpha():
                if not protected:
                    texts[k] = text[:i] + ch.upper() + text[i + 1 :]
                return texts
    return texts
