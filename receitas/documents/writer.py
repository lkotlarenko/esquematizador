"""Create new Word documents from approved recipes."""

import os
import re
import tempfile
from pathlib import Path

from docx import Document
from docx.shared import Pt

from receitas.documents.formatting import (
    apply_ingredient_style,
    configured_template,
    linked_text,
    omit_empty,
    recipe_title,
    validate_options,
)
from receitas.documents.template import render_template
from receitas.domain.review import eligible_for_export, needs_warning
from receitas.storage.files import day_name, publish_file, safe_filename, xml_safe


def save_document(recipe, template, iso, root, automatic=False, author='', formatting=None):
    opts = validate_options(formatting)
    template = omit_empty(configured_template(template, opts), author, opts)
    if not eligible_for_export(recipe, automatic):
        raise ValueError('Revise e aprove a receita antes de gerar.')
    if recipe.get('approved') and not all(
        recipe.get(k, '').strip() for k in ('name', 'channel', 'ingredients')
    ):
        raise ValueError('Receita aprovada com campos incompletos.')
    warning = needs_warning(recipe)
    if xml_safe(recipe['ingredients']) != recipe['ingredients']:
        raise ValueError(
            'Ingredientes contêm caracteres inválidos. Cole a lista como texto simples e revise.'
        )
    if '$IngredientsList$' not in template:
        raise ValueError('Modelo sem marcador de ingredientes.')
    folder = Path(root).expanduser() / day_name(iso)
    folder.mkdir(parents=True, exist_ok=True)
    base = safe_filename(
        re.sub(r'[<>:"/\\|?*\x00-\x1f]+', ' ', recipe_title(recipe['name'])) or f'Receita {recipe["id"]}'
    )
    path = folder / (base + '.docx')
    # Never overwrite a previous export or a file edited externally.
    i = 2
    while path.exists():
        path = folder / (f'{base} ({i}).docx')
        i += 1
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
            if source_line.strip() == '$IngredientsList$':
                from receitas.documents.updater import TRANSCRIPT_LABEL

                if line != TRANSCRIPT_LABEL:
                    apply_ingredient_style(paragraph, line, opts['ingredient_bullets'])
    fd, tmp = tempfile.mkstemp(suffix='.docx', dir=folder)
    os.close(fd)
    try:
        doc.save(tmp)
        with open(tmp, 'rb+') as staged:
            os.fsync(staged.fileno())
        try:
            publish_file(tmp, path)
        except FileExistsError:
            raise ValueError('Nome ocupado durante a gravação; tente novamente.') from None
    finally:
        Path(tmp).unlink(missing_ok=True)
    return str(path.resolve())
