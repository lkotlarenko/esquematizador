"""Create new Word documents from approved recipes."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.text.run import Run

from receitas.documents.formatting import hyperlink, recipe_title, validate_options
from receitas.documents.lists import LIST_STYLES, place_item, prepare_lists
from receitas.documents.template import BOOKMARK, Paragraph, render
from receitas.documents.templates import STYLE_DEFAULTS, clean_template, default_template
from receitas.domain.review import eligible_for_export, needs_warning
from receitas.domain.sanitize import clean_recipe, scrub
from receitas.storage.files import day_name, publish_file, safe_filename

if TYPE_CHECKING:
    from docx.document import Document as DocxDocument
    from docx.text.paragraph import Paragraph as DocxParagraph

WARNING_COLOR = 'A33D28'


ALIGN = {
    'center': WD_ALIGN_PARAGRAPH.CENTER,
    'right': WD_ALIGN_PARAGRAPH.RIGHT,
    'justify': WD_ALIGN_PARAGRAPH.JUSTIFY,
}


def new_document() -> DocxDocument:
    """An empty Word document with the built-in look (font, size, line spacing)."""
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = STYLE_DEFAULTS['font']
    style.font.size = Pt(STYLE_DEFAULTS['size'])
    style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.line_spacing = 1.15
    prepare_lists(doc)  # same alignment in every part of a list, in Word and in Google Docs
    return doc


def style_run(run: Run, style: dict[str, Any], warning: bool = False) -> None:
    """Only what differs from the document default is written, like Word itself does."""
    font = run.font
    if style['font'] != STYLE_DEFAULTS['font']:
        font.name = style['font']
    if style['size'] != STYLE_DEFAULTS['size']:
        font.size = Pt(style['size'])
    if style['bold'] or warning:
        font.bold = True
    if style['italic']:
        font.italic = True
    if style['underline']:
        font.underline = True
    if warning:
        font.color.rgb = RGBColor.from_string(WARNING_COLOR)
    elif style['color']:
        font.color.rgb = RGBColor.from_string(style['color'])
    if style['highlight']:
        shading = OxmlElement('w:shd')
        shading.set(qn('w:val'), 'clear')
        shading.set(qn('w:color'), 'auto')
        shading.set(qn('w:fill'), style['highlight'])
        run._r.get_or_add_rPr().append(shading)  # shd is the last property we write


DIVIDER_COLOR = 'BFBFBF'


def add_divider(doc: DocxDocument) -> DocxParagraph:
    """The thin line after a part: an empty, tiny paragraph with a bottom border (Word and
    Google Docs both show paragraph borders the same way)."""
    paragraph = doc.add_paragraph()
    props = paragraph._p.get_or_add_pPr()
    borders = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    for key, value in (('val', 'single'), ('sz', '6'), ('space', '1'), ('color', DIVIDER_COLOR)):
        bottom.set(qn(f'w:{key}'), value)
    borders.append(bottom)
    props.append(borders)
    mark = OxmlElement('w:rPr')
    size = OxmlElement('w:sz')
    size.set(qn('w:val'), '8')  # 4 pt: the line sits close under the part
    mark.append(size)
    props.append(mark)
    return paragraph


def add_paragraph(doc: DocxDocument, item: Paragraph) -> DocxParagraph:
    """Write one template paragraph into the document, with its style and links."""
    if item.role == 'divider':
        return add_divider(doc)
    paragraph = doc.add_paragraph()
    style = item.style
    text = scrub(item.text)
    links = {scrub(label): url for label, url in item.links.items()} if item.links else {}
    pattern = '|'.join(re.escape(x) for x in sorted(links, key=len, reverse=True)) if links else None
    end = 0
    for match in re.finditer(pattern, text) if pattern else ():
        if match.start() > end:
            style_run(paragraph.add_run(text[end : match.start()]), style)
        hyperlink(paragraph, match.group(), links[match.group()])
        link_run = Run(paragraph._p.findall(qn('w:hyperlink'))[-1].find(qn('w:r')), paragraph)
        style_run(link_run, dict(style, underline=False, color=''))
        end = match.end()
    if text[end:] or not text:
        style_run(paragraph.add_run(text[end:]), style, warning=item.role == 'warning')
    fmt = paragraph.paragraph_format
    if item.role in ('item', 'listed') and style['list'] in LIST_STYLES:
        paragraph.style = LIST_STYLES[style['list']]
        place_item(doc, paragraph, LIST_STYLES[style['list']])
        fmt.space_after = Pt(style['space_after'])
        fmt.line_spacing = 1.15
    elif not text:
        if style['size'] != STYLE_DEFAULTS['size']:
            # An empty line keeps the size of its section, so the gaps look even.
            mark = OxmlElement('w:rPr')
            size = OxmlElement('w:sz')
            size.set(qn('w:val'), str(int(style['size'] * 2)))
            mark.append(size)
            paragraph._p.get_or_add_pPr().append(mark)
        return paragraph
    elif style['space_after']:
        fmt.space_after = Pt(style['space_after'])
    if style['align'] in ALIGN:
        fmt.alignment = ALIGN[style['align']]
    return paragraph


def add_bookmark(first: DocxParagraph, last: DocxParagraph, name: str = BOOKMARK, ident: str = '0') -> None:
    """Mark the ingredient list with a bookmark so "Atualizar documento" can find it later."""
    start = OxmlElement('w:bookmarkStart')
    start.set(qn('w:id'), ident)
    start.set(qn('w:name'), name)
    p = first._p
    position = 1 if p.pPr is not None else 0
    p.insert(position, start)
    end = OxmlElement('w:bookmarkEnd')
    end.set(qn('w:id'), ident)
    last._p.append(end)


def restart_numbering(
    doc: DocxDocument, paragraph: DocxParagraph, cache: dict[int, Any], section: int
) -> None:
    """Each numbered section counts from 1 (Word's "List Number" style alone keeps counting)."""
    if section not in cache:
        numbering = doc.part.numbering_part.element
        style_num = doc.styles['List Number'].element.pPr.numPr.numId.val
        abstract = numbering.num_having_numId(style_num).abstractNumId.val
        num = numbering.add_num(abstract)
        num.add_lvlOverride(ilvl=0).add_startOverride(1)
        cache[section] = num.numId
    place_item(doc, paragraph, 'List Number', cache[section])


def build_document(paragraphs: list[Paragraph]) -> DocxDocument:
    """The whole Word document for a filled template."""
    doc = new_document()
    first: DocxParagraph | None = None
    numbers: dict[int, Any] = {}
    for item in paragraphs:
        paragraph = add_paragraph(doc, item)
        if item.role in ('item', 'listed') and item.style['list'] == 'number':
            restart_numbering(doc, paragraph, numbers, item.section)
        if item.bookmark_start:
            first = paragraph
        if item.bookmark_end and first is not None:
            add_bookmark(first, paragraph)
    return doc


MAX_NAME = 80


def short_name(name: str, limit: int = MAX_NAME) -> str:
    """Keep file names short: Windows and Word can't open paths longer than 260 characters."""
    name = ' '.join(name.split())
    if len(name) <= limit:
        return name
    cut = name[:limit].rsplit(' ', 1)[0] if ' ' in name[:limit] else name[:limit]
    return cut.rstrip(' .,;:-')


VIDEO_MARK = 'youtube:'


def made_for(path: Path) -> str | None:
    """The video a document was made from by this program (read from its properties), or None."""
    import zipfile

    try:
        with zipfile.ZipFile(path) as archive:
            core = archive.read('docProps/core.xml').decode('utf-8', 'replace')
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    found = re.search(
        r'<dc:identifier>' + re.escape(VIDEO_MARK) + r'([A-Za-z0-9_-]{11})</dc:identifier>', core
    )
    return found.group(1) if found else None


def keep_aside(path: Path, folder: Path) -> Path:
    """Move an earlier copy into ``folder`` (never deleted), under a name with the time."""
    from datetime import datetime

    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'{path.stem} (antes de {datetime.now():%H-%M-%S}){path.suffix}'
    i = 2
    while target.exists():
        target = folder / f'{path.stem} (antes de {datetime.now():%H-%M-%S}) {i}{path.suffix}'
        i += 1
    shutil.move(str(path), str(target))
    return target


def save_document(
    recipe: dict[str, Any],
    template: dict[str, Any] | None,
    iso: str,
    root: Path | str,
    automatic: bool = False,
    author: str = '',
    brand: dict[str, Any] | None = None,
    variables: dict[str, str] | None = None,
    replace_own: bool = False,
    backups: Path | str | None = None,
) -> str:
    """Create a new .docx for an approved recipe.

    Never overwrites someone else's file. With ``replace_own`` (Google Drive in use), an earlier copy
    made by this program for the same video takes the new one's place instead of a "(2)" name; the
    earlier copy is moved to ``backups`` first.
    """
    # Saved recipes from older versions may still carry hidden characters: never into the document.
    recipe = clean_recipe(dict(recipe))
    opts = validate_options(brand)
    template = clean_template(template) if template is not None else default_template()
    if not eligible_for_export(recipe, automatic):
        raise ValueError('Revise e aprove a receita antes de gerar.')
    if recipe.get('approved') and not all(
        recipe.get(k, '').strip() for k in ('name', 'channel', 'ingredients')
    ):
        raise ValueError('Receita aprovada com campos incompletos.')
    warning = needs_warning(recipe)
    folder = Path(root).expanduser() / day_name(iso)
    folder.mkdir(parents=True, exist_ok=True)
    base = safe_filename(
        short_name(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', ' ', recipe_title(recipe['name'])))
        or f'Receita {recipe["id"]}'
    )
    path = folder / (base + '.docx')
    if replace_own and path.exists() and made_for(path) == recipe['id']:
        keep_aside(path, Path(backups) if backups else folder / '.anteriores')
    # Never overwrite a previous export or a file edited externally.
    i = 2
    while path.exists():
        path = folder / (f'{base} ({i}).docx')
        i += 1
    doc = build_document(
        render(recipe, template, iso, warning=warning, author=author, brand=opts, variables=variables)
    )
    doc.core_properties.identifier = VIDEO_MARK + recipe['id']  # which video this document came from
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
