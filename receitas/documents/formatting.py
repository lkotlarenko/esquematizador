"""Local editorial formatting. No model calls or changes to source evidence."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlsplit

from receitas.domain.parts import is_heading

# python-docx is imported inside the two functions that write Word files: loading it takes a
# noticeable moment, and the window doesn't need it to open.

if TYPE_CHECKING:
    from docx.text.paragraph import Paragraph

# The promo sentence uses {perfil} (3.1 wrote $SocialHandle$) for the profile. Everything is
# empty by default; the setup wizard and Settings fill it in. Template lines whose
# values are empty are left out of the document instead of printing a half sentence.
FORMAT_DEFAULTS = {
    'social_handle': '',
    'social_url': '',
    'social_text': 'Gostou? Siga {perfil} para mais receitas como essa!',
    # {ingredientes_linha} with the ingredient names only ("farinha, leite"); see domain/names.py.
    'inline_without_quantities': True,
}


# 3.1 kept these switches in the settings; since 3.2 they belong to each template.
LEGACY_FORMATTING_KEYS = (
    'ingredient_bullets',
    'video_hyperlinks',
    'channel_on_next_line',
    'social_hyperlink',
)


BRAND_KEYS = ('social_handle', 'social_url', 'social_text')


# Pre-3.0 names. Older versions only knew one social network.
_RENAMED = {
    'instagram_handle': 'social_handle',
    'instagram_url': 'social_url',
    'instagram_hyperlink': 'social_hyperlink',
}


_LEGACY_PLACEHOLDER = '$InstagramHandle$'


LEGACY_SOCIAL_TEXT = 'Gostou? Siga o {perfil} no Instagram. Lá tem receitinhas como essa todos os dias!'


# Generic patterns: they capture whatever name/handle an old template contained.
_LEGACY_SOCIAL_LINE = re.compile(
    r'Gostou\? Siga o (@[\w.]+) no Instagram\. Lá tem receitinhas como essa todos os dias\.'
)


_LEGACY_CREDIT = re.compile(r'Receita escrita por (?!\$Author\$)([^\n{}$]+?) em \{date\}\.')


CREDIT_LINE = 'Receita escrita por $Author$ em {date}.'


def options(values: dict[Any, Any] | None = None) -> dict[str, Any]:
    """The document options (profile, links, credit…), with defaults for anything missing."""
    return {k: (values or {}).get(k, v) for k, v in FORMAT_DEFAULTS.items()}


def migrate_template(template: str) -> str:
    """Turn a 3.1 text template into the current wildcards, changing only the known old lines."""
    # Only replace the known old standard lines; custom surrounding text stays intact.
    template = template.replace('$Link$- $ChannelName$', '$Link$\n$ChannelName$').replace(
        _LEGACY_PLACEHOLDER, '$SocialHandle$'
    )
    template = _LEGACY_SOCIAL_LINE.sub('$SocialText$', template)
    return _LEGACY_CREDIT.sub(lambda _: CREDIT_LINE, template)


def migrate_settings(data: dict[Any, Any], legacy: bool = False) -> dict[Any, Any]:
    """Rename old keys and move hardcoded names from old templates into settings."""
    data = dict(data)
    for old, new in _RENAMED.items():
        if old in data:
            value = data.pop(old)
            data.setdefault(new, value)
    if isinstance(data.get('social_text'), str):
        data['social_text'] = (
            data['social_text'].replace(_LEGACY_PLACEHOLDER, '{perfil}').replace('$SocialHandle$', '{perfil}')
        )
    template = data.get('template')
    if isinstance(template, str):
        credit = _LEGACY_CREDIT.search(template)
        social = _LEGACY_SOCIAL_LINE.search(template)
        if credit and not str(data.get('author', '')).strip():
            data['author'] = credit.group(1).strip()
        if social:
            if not str(data.get('social_handle', '')).strip():
                data['social_handle'] = social.group(1)
            data.setdefault('social_text', LEGACY_SOCIAL_TEXT)
        data['template'] = migrate_template(template)
    # 3.8–3.9 kept a separate greeting name; there is one name now. Keep hers if "Seu nome" was empty.
    nickname = data.pop('nickname', '')
    if isinstance(nickname, str) and nickname.strip() and not str(data.get('author', '') or '').strip():
        data['author'] = nickname.strip()
    if legacy:
        data.setdefault('social_text', LEGACY_SOCIAL_TEXT)
    return data


def recipe_title(name: str) -> str:
    """Sentence case: only the first letter upper-case, even after an emoji or a quote."""
    text = ' '.join(unicodedata.normalize('NFC', name).replace('_', ' ').split()).strip(' !?.').lower()
    for i, ch in enumerate(text):
        if ch.isalpha():
            return text[:i] + ch.upper() + text[i + 1 :]
        if ch.isdigit():
            return text  # "3 ingredientes…" stays as is, like before
    return text


def ingredient_text(line: str) -> str:
    """An ingredient line without a bullet copied from the description (quantities stay)."""
    # Strip redundant source bullets, but never a numeric quantity or negative sign.
    return re.sub(r'^(?:[•●▪◦‣]\s*|[-–—*]\s+)+', '', line.strip())


def is_ingredient(line: str) -> bool:
    """True for a real ingredient line (not a heading such as "Massa:" or an empty line)."""

    text = line.strip()
    heading = is_heading(text)
    return (
        bool(text)
        and not heading
        and line.strip() != 'CONFERIR LISTA:'
        and not line.startswith('Fonte: transcrição do vídeo —')
    )


def apply_ingredient_style(paragraph: Paragraph, line: str, bullets: bool) -> None:
    """Format an updated ingredient paragraph like the rest of the list (bullets or plain)."""
    from docx.shared import Pt, RGBColor

    from receitas.documents.lists import place_item, prepare_lists

    if bullets and is_ingredient(line):
        paragraph.style = 'List Bullet'
        doc = cast(Any, paragraph.part).document
        prepare_lists(doc)
        place_item(doc, paragraph, 'List Bullet')
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.15
    elif line.strip() == 'CONFERIR LISTA:':
        for run in paragraph.runs:
            run.bold = True
            run.font.color.rgb = RGBColor.from_string('A33D28')


def valid_https_url(value: str) -> bool:
    """True for a plain ``https://`` address with a real host name and no login inside."""
    try:
        url = urlsplit(value)
        return (
            url.scheme == 'https'
            and bool(url.hostname)
            and '.' in (url.hostname or '')
            and not url.username
            and not url.password
            and url.port in (None, 443)
            and not any(c.isspace() for c in value)
        )
    except ValueError:
        return False


def validate_options(values: dict[str, Any] | None) -> dict[str, Any]:
    """The document options, checked; raises ValueError with a plain message when one is unusable."""
    opts = options(values)
    for key in BRAND_KEYS:
        if not isinstance(opts[key], str) or any(ord(c) < 32 for c in opts[key]) or len(opts[key]) > 2000:
            raise ValueError('Use uma única linha nos campos de divulgação.')
    handle = opts['social_handle'].strip()
    if handle and not re.fullmatch(r'@?[\w.\-]{1,60}', handle):
        raise ValueError('Escreva o perfil em uma única palavra, sem espaços (ex.: @seu_perfil).')
    url = opts['social_url'].strip()
    if url and not valid_https_url(url):
        raise ValueError(
            'O endereço do perfil precisa começar com https:// (ex.: https://exemplo.com/seu_perfil).'
        )
    return opts


def hyperlink(paragraph: Paragraph, label: str, url: str) -> None:
    """Add a clickable link to a Word paragraph."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    rid = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement('w:hyperlink')
    link.set(qn('r:id'), rid)
    run = OxmlElement('w:r')
    props = OxmlElement('w:rPr')
    color = OxmlElement('w:color')
    color.set(qn('w:val'), '0563C1')
    props.append(color)
    underline = OxmlElement('w:u')
    underline.set(qn('w:val'), 'single')
    props.append(underline)
    run.append(props)
    text = OxmlElement('w:t')
    text.text = label
    run.append(text)
    link.append(run)
    paragraph._p.append(link)
