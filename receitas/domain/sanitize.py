"""Text without the characters nobody can see, so documents open cleanly everywhere (Google Docs too).

Recipe text arrives from YouTube descriptions, captions and the AI's answers. Besides the words, it
can carry characters people never typed on purpose: zero-width spaces, word joiners, soft hyphens,
direction marks, "tag" characters used as hidden watermarks, unusual spaces (the narrow no-break
space AI models like to write between a number and its unit), accents stored as two pieces, and
control bytes. Word mostly hides them; Google Docs can show a jumpy cursor or broken words.

Two levels:

* :func:`scrub` removes what can't be seen and turns every unusual space or line break into the
  ordinary one, and nothing else: spacing and blank lines are left exactly as they were. It is the
  last pass before text goes into a document, so the person's own templates keep their layout.
* :func:`clean` also tidies the spacing (one space between words, no spaces at the ends of a line),
  for text read from a video or written by the AI. ``single_line`` turns line breaks into spaces,
  for a title, a channel or one ingredient.

Never touched: letters and accents, numbers and fractions (½ stays ½), punctuation, emoji (a ZWJ or
a variation selector that is part of an emoji such as 👩\u200d🍳 or ❤\ufe0f stays), and intended line breaks.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Every line break Unicode knows (CR LF, CR, vertical tab, form feed, NEL, line/paragraph separators).
_BREAKS = re.compile('\r\n|[\r\x0b\x0c\x85\u2028\u2029]')
# Spaces that look like a space but aren't the ordinary one (tab handled separately). The last three
# are blank letters (Braille blank, Hangul fillers) used in descriptions to space lines apart.
_SPACES = re.compile('[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000\u2800\u3164\uffa0]')
# Invisible marks that Unicode doesn't list with the formatting ones.
_OTHER_INVISIBLE = {0x180E, 0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0xFFFC}
_RUNS = re.compile('[ \t]{2,}')
_ZWJ = '\u200d'
_KEYCAP = '⃣'
# A subdivision flag (England, Scotland, Wales): black flag + tag letters + cancel tag.
_TAG_FLAG = re.compile('\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f')


def _emoji_like(char: str) -> bool:
    """A pictograph or symbol an emoji sequence can join (🍳, ❤, ☕, skin tones)."""
    return bool(char) and unicodedata.category(char) in ('So', 'Sk', 'Sm')


def _invisible(char: str) -> bool:
    """Characters that never show: formatting marks (Cf), controls (Cc), lone surrogates (Cs),
    noncharacters, and variation selectors (handled by the caller when they belong to an emoji)."""
    code = ord(char)
    if char in '\n\t':
        return False
    category = unicodedata.category(char)
    if category in ('Cf', 'Cc', 'Cs'):
        return True
    if 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF:  # variation selectors
        return True
    if 0xFDD0 <= code <= 0xFDEF or (code & 0xFFFE) == 0xFFFE:  # noncharacters (U+FFFE, U+FFFF…)
        return True
    return code in _OTHER_INVISIBLE


def _keep(text: str, i: int) -> bool:
    """Whether the invisible character at ``i`` is part of an emoji and must stay."""
    char = text[i]
    before = text[i - 1] if i else ''
    after = text[i + 1] if i + 1 < len(text) else ''
    code = ord(char)
    if 0xFE00 <= code <= 0xFE0F:
        # ❤\ufe0f (symbol + VS16) or 1\ufe0f⃣ (digit/#/* + VS16 + keycap).
        return _emoji_like(before) or (after == _KEYCAP and before != '' and before in '0123456789#*')
    if char == _ZWJ:
        # 👩\u200d🍳: a joiner between two pictographs (a selector or skin tone may sit before it).
        left = before
        if left and (0xFE00 <= ord(left) <= 0xFE0F) and i >= 2:
            left = text[i - 2]
        return _emoji_like(left) and _emoji_like(after)
    return False


def _strip_invisible(text: str) -> str:
    if text.isascii():
        return ''.join(c for c in text if c in '\n\t' or ' ' <= c <= '~')
    flags = {m.start(): m.end() for m in _TAG_FLAG.finditer(text)}
    out: list[str] = []
    i = 0
    while i < len(text):
        if i in flags:
            out.append(text[i : flags[i]])
            i = flags[i]
            continue
        char = text[i]
        if not _invisible(char) or _keep(text, i):
            out.append(char)
        i += 1
    return ''.join(out)


def scrub(text: Any, single_line: bool = False) -> str:
    """The text without invisible characters, with ordinary spaces and ``\\n`` line breaks, and
    accents as single characters (NFC). Spacing is otherwise left as it was."""
    text = '' if text is None else str(text)
    if not text:
        return text
    text = unicodedata.normalize('NFC', text)
    text = _BREAKS.sub('\n', text)
    text = _SPACES.sub(' ', text)
    # Once more: a letter and its accent may have been kept apart by what was just removed.
    text = unicodedata.normalize('NFC', _strip_invisible(text))
    if single_line:
        text = text.replace('\n', ' ').replace('\t', ' ')
    return text


def clean(text: Any, single_line: bool = False) -> str:
    """:func:`scrub`, plus one space between words and none at the ends of each line.

    Tabs become spaces as well. Blank lines between paragraphs are kept (only their spaces go).
    """
    text = scrub(text, single_line).replace('\t', ' ')
    if single_line:
        return _RUNS.sub(' ', text).strip()
    return '\n'.join(_RUNS.sub(' ', line).strip() for line in text.split('\n'))


def clean_line(text: Any) -> str:
    """One line of clean text: a title, a channel name, one ingredient."""
    return clean(text, single_line=True)


#: Recipe fields and how each one is cleaned (True: one line; False: several lines).
RECIPE_FIELDS = {
    'name': True,
    'channel': True,
    'video_title': True,
    'ingredients': False,
    'description': False,
    'transcript': False,
    'note': False,
}


def clean_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
    """The text fields of a recipe cleaned in place (also returned), names for the one-line list too."""
    for key, single in RECIPE_FIELDS.items():
        value = recipe.get(key)
        if isinstance(value, str) and value:
            recipe[key] = clean(value, single)
    names = recipe.get('inline_names')
    if isinstance(names, dict) and isinstance(names.get('names'), list):
        recipe['inline_names'] = dict(
            names, names=[clean_line(n) if isinstance(n, str) else n for n in names['names']]
        )
    return recipe
