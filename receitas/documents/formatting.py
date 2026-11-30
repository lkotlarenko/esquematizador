"""Local editorial formatting. No model calls or changes to source evidence."""

import re
import unicodedata
from urllib.parse import urlsplit

from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from receitas.domain.audit import _SECTION

# Placeholders: $SocialHandle$ (profile), $SocialText$ (promo sentence). Everything is
# empty by default; the setup wizard and Settings fill it in. Lines whose values are
# empty are left out of the document instead of printing a half sentence.
FORMAT_DEFAULTS = {
    'ingredient_bullets': True,
    'video_hyperlinks': True,
    'channel_on_next_line': True,
    'social_hyperlink': True,
    'social_handle': '',
    'social_url': '',
    'social_text': 'Gostou? Siga $SocialHandle$ para mais receitas como essa!',
}


FORMATTING_KEYS = ('ingredient_bullets', 'video_hyperlinks', 'channel_on_next_line', 'social_hyperlink')


BRAND_KEYS = ('social_handle', 'social_url', 'social_text')


# Pre-3.0 names. Older versions only knew one social network.
_RENAMED = {
    'instagram_handle': 'social_handle',
    'instagram_url': 'social_url',
    'instagram_hyperlink': 'social_hyperlink',
}


_LEGACY_PLACEHOLDER = '$InstagramHandle$'


LEGACY_SOCIAL_TEXT = 'Gostou? Siga o $SocialHandle$ no Instagram. Lá tem receitinhas como essa todos os dias!'


# Generic patterns: they capture whatever name/handle an old template contained.
_LEGACY_SOCIAL_LINE = re.compile(
    r'Gostou\? Siga o (@[\w.]+) no Instagram\. Lá tem receitinhas como essa todos os dias\.'
)


_LEGACY_CREDIT = re.compile(r'Receita escrita por (?!\$Author\$)([^\n{}$]+?) em \{date\}\.')


CREDIT_LINE = 'Receita escrita por $Author$ em {date}.'


def options(values=None):
    return {k: (values or {}).get(k, v) for k, v in FORMAT_DEFAULTS.items()}


def migrate_template(template):
    # Only replace the known old standard lines; custom surrounding text stays intact.
    template = template.replace('$Link$- $ChannelName$', '$Link$\n$ChannelName$').replace(
        _LEGACY_PLACEHOLDER, '$SocialHandle$'
    )
    template = _LEGACY_SOCIAL_LINE.sub('$SocialText$', template)
    return _LEGACY_CREDIT.sub(lambda _: CREDIT_LINE, template)


def migrate_settings(data, legacy=False):
    """Rename old keys and move hardcoded names from old templates into settings."""
    data = dict(data)
    for old, new in _RENAMED.items():
        if old in data:
            value = data.pop(old)
            data.setdefault(new, value)
    if isinstance(data.get('social_text'), str):
        data['social_text'] = data['social_text'].replace(_LEGACY_PLACEHOLDER, '$SocialHandle$')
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
    if legacy:
        data.setdefault('social_text', LEGACY_SOCIAL_TEXT)
    return data


def omit_empty(template, author, formatting=None):
    """Drop template lines whose only purpose is an empty credit or promo."""
    opts = options(formatting)
    no_author = not (author or '').strip()
    no_social = not opts['social_handle'].strip()
    kept = [
        line
        for line in template.split('\n')
        if not (no_author and '$Author$' in line)
        and not (no_social and ('$SocialText$' in line or '$SocialHandle$' in line))
    ]
    return '\n'.join(kept)


def recipe_title(name):
    text = unicodedata.normalize('NFC', name).replace('_', ' ')
    return ' '.join(text.split()).strip(' !?.').capitalize()


def configured_template(template, formatting=None):
    template = migrate_template(template).replace('\r\n', '\n')
    if not options(formatting)['channel_on_next_line']:
        template = template.replace('$Link$\n$ChannelName$', '$Link$ - $ChannelName$')
    return template


def ingredient_text(line):
    # Strip redundant source bullets, but never a numeric quantity or negative sign.
    return re.sub(r'^(?:[•●▪◦‣]\s*|[-–—*]\s+)+', '', line.strip())


def is_ingredient(line):

    text = line.strip()
    heading = bool(
        _SECTION.fullmatch(text)
        and (text.endswith(':') or re.match(r'^(?:para\s|ingredientes\s)', text, re.I))
    )
    return (
        bool(text)
        and not heading
        and line.strip() != 'CONFERIR LISTA:'
        and not line.startswith('Fonte: transcrição do vídeo —')
    )


def apply_ingredient_style(paragraph, line, bullets):
    if bullets and is_ingredient(line):
        paragraph.style = 'List Bullet'
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.15
    elif line.strip() == 'CONFERIR LISTA:':
        for run in paragraph.runs:
            run.bold = True
            run.font.color.rgb = RGBColor.from_string('A33D28')


def valid_https_url(value):
    try:
        url = urlsplit(value)
        return (
            url.scheme == 'https'
            and bool(url.hostname)
            and '.' in url.hostname
            and not url.username
            and not url.password
            and url.port in (None, 443)
            and not any(c.isspace() for c in value)
        )
    except ValueError:
        return False


def validate_options(values):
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


def hyperlink(paragraph, label, url):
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


def linked_text(paragraph, text, links):
    if not links:
        paragraph.add_run(text)
        return
    pattern = '|'.join(re.escape(x) for x in sorted(links, key=len, reverse=True))
    end = 0
    for match in re.finditer(pattern, text):
        if match.start() > end:
            paragraph.add_run(text[end : match.start()])
        hyperlink(paragraph, match.group(), links[match.group()])
        end = match.end()
    if end < len(text):
        paragraph.add_run(text[end:])
