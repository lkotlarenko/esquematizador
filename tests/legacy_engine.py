"""The 3.1 document engine, frozen as a reference.

Migration promises that every 3.1 user keeps getting the very same documents. The
tests build the same recipe with this copy of the old code and with the new template
engine, and compare the files paragraph by paragraph.
"""

import re
from datetime import date

from docx import Document
from docx.shared import Pt

from receitas.documents.formatting import (
    apply_ingredient_style,
    hyperlink,
    migrate_template,
    options,
    recipe_title,
)
from receitas.documents.templates import LEGACY_TEMPLATE
from receitas.documents.updater import TRANSCRIPT_LABEL, ingredient_block

TEMPLATE = LEGACY_TEMPLATE


def xml_safe(text):
    """The text without characters Word documents can't contain (as 3.1 did it)."""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', '', text)


LEGACY_DEFAULTS = {
    'ingredient_bullets': True,
    'video_hyperlinks': True,
    'channel_on_next_line': True,
    'social_hyperlink': True,
}


def flags(values=None):
    return {k: (values or {}).get(k, v) for k, v in LEGACY_DEFAULTS.items()}


def omit_empty(template, author, formatting=None):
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


def configured_template(template, formatting=None):
    template = migrate_template(template).replace('\r\n', '\n')
    if not flags(formatting)['channel_on_next_line']:
        template = template.replace('$Link$\n$ChannelName$', '$Link$ - $ChannelName$')
    return template


def render_template(recipe, template, iso, warning=False, author='', formatting=None):
    author = author or ''
    opts = dict(options(formatting), **flags(formatting))
    template = omit_empty(configured_template(template, opts), author, opts)
    name = recipe_title(recipe['name']) or f'Receita {recipe["id"]}'
    link = 'https://www.youtube.com/watch?v=' + recipe['id']
    handle = opts['social_handle'].strip()
    values = {
        '$Link$': link,
        '$ChannelName$': recipe['channel'] or '[Canal não identificado]',
        '$RecipeNameCapitalized$': name,
        '$RecipeName$': name.lower(),
        '$IngredientsList$': '\n'.join(
            ingredient_block(
                recipe['ingredients'],
                warning,
                recipe.get('source_kind', 'description'),
                bullets=opts['ingredient_bullets'],
            )
        ),
        '$Author$': author.strip(),
        '$SocialHandle$': handle,
        '$SocialText$': opts['social_text'].replace('$SocialHandle$', handle),
        '{date}': date.fromisoformat(iso).strftime('%d/%m/%Y'),
    }
    return xml_safe(re.sub('|'.join(re.escape(k) for k in values), lambda m: values[m.group()], template))


def build(recipe, template, iso, warning=False, author='', formatting=None):
    """The python-docx Document 3.1 would have saved (before writing it to disk)."""
    opts = dict(options(formatting), **flags(formatting))
    template = omit_empty(configured_template(template, opts), author, opts)
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.line_spacing = 1.15
    for source_line in template.strip('\n').split('\n'):
        rendered = render_template(recipe, source_line, iso, warning=warning, author=author, formatting=opts)
        for line in rendered.split('\n'):
            paragraph = doc.add_paragraph()
            links = {}
            if opts['video_hyperlinks'] and '$Link$' in source_line:
                url = 'https://www.youtube.com/watch?v=' + recipe['id']
                links[url] = url
            handle, url = opts['social_handle'].strip(), opts['social_url'].strip()
            if (
                opts['social_hyperlink']
                and handle
                and url
                and ('$SocialText$' in source_line or '$SocialHandle$' in source_line)
            ):
                links[handle] = url
            linked_text(paragraph, line, links)
            if source_line.strip() == '$IngredientsList$' and line != TRANSCRIPT_LABEL:
                apply_ingredient_style(paragraph, line, opts['ingredient_bullets'])
    return doc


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
