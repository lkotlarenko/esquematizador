"""Editorial naming, stable warning summaries and safe in-place ingredient updates."""

from __future__ import annotations

import hashlib
import os
import tempfile
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from receitas.documents.formatting import apply_ingredient_style, ingredient_text, is_ingredient
from receitas.documents.lists import straighten
from receitas.domain.sanitize import clean
from receitas.errors import AppError

if TYPE_CHECKING:
    from docx.document import Document as DocxDocument
    from docx.oxml.text.paragraph import CT_P
    from docx.text.paragraph import Paragraph


# python-docx loads only when a Word file is read or changed (the window opens faster without it).
def qn(tag: str) -> str:
    """The full XML name of a Word tag like ``w:r``."""
    from docx.oxml.ns import qn as full_name

    return str(full_name(tag))


def OxmlElement(tag: str) -> Any:  # noqa: N802 (python-docx's name)
    """A new Word XML element."""
    from docx.oxml import OxmlElement as element

    return element(tag)


def Document(source: Any) -> DocxDocument:  # noqa: N802 (python-docx's name)
    """Open a Word document."""
    from docx import Document as open_document

    return open_document(source)


def paragraph_of(element: Any, parent: Any) -> Paragraph:
    """A python-docx paragraph for an XML paragraph."""
    from docx.text.paragraph import Paragraph as WordParagraph

    return WordParagraph(element, parent)


TRANSCRIPT_LABEL = 'Fonte: transcrição do vídeo — confira as quantidades e os ingredientes.'

BOOKMARK = 'Ingredientes'


SAFE_TAGS = {
    'p',
    'pPr',
    'r',
    'rPr',
    't',
    'b',
    'color',
    'rFonts',
    'sz',
    'szCs',
    'i',
    'u',
    'spacing',
    'jc',
    'lang',
    'pStyle',
    'keepNext',
    'keepLines',
    'widowControl',
    'ind',
    'numPr',
    'ilvl',
    'numId',
    'proofErr',
    'shd',
    'bookmarkStart',
    'bookmarkEnd',
}


def copy_paragraph(model: CT_P, text: str) -> CT_P:
    """A copy of an ingredient line with new text, keeping its look (font, list, colors)."""
    p = deepcopy(model)
    runs = [r for r in p if r.tag == qn('w:r')]
    props = deepcopy(runs[0].find(qn('w:rPr'))) if runs else None
    for child in list(p):
        if child.tag != qn('w:pPr'):
            p.remove(child)
    run = OxmlElement('w:r')
    if props is not None:
        run.append(props)
    t = OxmlElement('w:t')
    t.text = text
    if text != text.strip():
        t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    run.append(t)
    p.append(run)
    return p


def unlisted(p: CT_P) -> CT_P:
    """The same paragraph without bullet or number (for a heading made from a list line)."""
    props = p.find(qn('w:pPr'))
    if props is not None:
        for tag in ('w:pStyle', 'w:numPr'):
            for child in props.findall(qn(tag)):
                props.remove(child)
    return p


class ListEdited(ValueError):
    """The list in the document isn't what the program wrote: she changed it in Word.

    ``found`` is the list as it is now in the document, ``expected`` what the program wrote.
    The update is never done silently in this case; the app asks her first.
    """

    def __init__(self, found: list[str], expected: list[str], formatting: bool = False) -> None:
        super().__init__(
            'Você mudou a lista de ingredientes no Word. Para não perder o que você escreveu, nada foi trocado.'
        )
        self.found, self.expected, self.formatting = found, expected, formatting


def _style_name(p: Paragraph) -> str | None:
    return p.style.name if p.style is not None else None


def _signature(p: Paragraph) -> tuple[Any, ...]:
    props = p._p.pPr
    kept = [
        el
        for el in (props if props is not None else [])
        if el.tag.rsplit('}', 1)[-1] not in ('bookmarkStart', 'bookmarkEnd', 'rPr')
    ]
    runs = [r for r in p._p if r.tag == qn('w:r')]
    looks = {str(r.find(qn('w:rPr')).xml) if r.find(qn('w:rPr')) is not None else '' for r in runs if r.text}
    return tuple(str(el.xml) for el in kept), tuple(sorted(looks))


def formatting_edited(block: list[Paragraph]) -> bool:
    """True when items of the list no longer look alike (e.g. she made one bold or red)."""
    items = [p for p in block if is_ingredient(p.text) and p.text.strip() != TRANSCRIPT_LABEL]
    signatures = {_signature(p) for p in items}
    return len(signatures) > 1 or any(len(sig[1]) > 1 for sig in signatures)


def bookmarked_block(
    doc: DocxDocument, before: list[str], replace_edits: bool = False
) -> list[Paragraph] | None:
    """The ingredient paragraphs inside the bookmark that 3.2+ documents carry, if any."""
    body = doc.element.body
    starts = [el for el in body.iter(qn('w:bookmarkStart')) if el.get(qn('w:name')) == BOOKMARK]
    if not starts:
        return None
    if len(starts) != 1:
        raise ValueError(CHANGED)
    ident = starts[0].get(qn('w:id'))
    end = next((el for el in body.iter(qn('w:bookmarkEnd')) if el.get(qn('w:id')) == ident), None)
    first, last = starts[0].getparent(), end.getparent() if end is not None else None
    paragraphs = doc.paragraphs
    elements = [p._p for p in paragraphs]
    if first not in elements or last not in elements:
        raise ValueError(CHANGED)
    block = paragraphs[elements.index(first) : elements.index(last) + 1]
    found = [p.text for p in block]
    if not replace_edits:
        # 3.18.1 could note a list with double spaces or hidden characters that its document never had.
        if found != before and found != clean('\n'.join(before)).split('\n'):
            raise ListEdited(found, before)
        if formatting_edited(block):
            raise ListEdited(found, before, formatting=True)
    return block


def list_changes(path: Path, row: dict[str, Any]) -> ListEdited | None:
    """Before updating: None if the list is as the program wrote it, else the ListEdited details.

    Other problems (file missing, open in Word, old document without bookmark) are left to the
    update itself, which explains them.
    """
    from io import BytesIO

    try:
        doc = Document(BytesIO(Path(path).read_bytes()))
        bookmarked_block(doc, old_block(row))
    except ListEdited as exc:
        return exc
    except (OSError, ValueError, KeyError):
        return None
    return None


def heading_block(doc: DocxDocument, before: list[str]) -> list[Paragraph]:
    """Documents made before 3.2: an "Ingredientes…" line, the list, then "Modo de preparo"."""
    paragraphs = doc.paragraphs
    texts = [p.text for p in paragraphs]
    starts = []
    for i in range(1, len(texts) - len(before)):
        if texts[i : i + len(before)] != before:
            continue
        preceding = next((x for x in reversed(texts[:i]) if x.strip()), '')
        following = next((x for x in texts[i + len(before) :] if x.strip()), '')
        if preceding.lower().startswith('ingredientes') and following.lower().startswith('modo de preparo'):
            starts.append(i)
    if len(starts) != 1:
        raise ValueError(CHANGED)
    return paragraphs[starts[0] : starts[0] + len(before)]


CHANGED = (
    'A seção de ingredientes mudou no Word ou o modelo é diferente. Nenhum arquivo foi substituído. '
    'Abra o documento e copie a lista corrigida manualmente.'
)


def ingredient_block(
    ingredients: str, warning: bool, source_kind: str = 'description', bullets: bool = False
) -> list[str]:
    """The ingredient lines exactly as they go into the document (case, bullets, warning)."""
    lines = ingredients.lower().split('\n')
    if bullets:
        lines = [ingredient_text(line) for line in lines]
    return (
        ([TRANSCRIPT_LABEL] if warning and source_kind == 'transcript' else [])
        + (['CONFERIR LISTA:'] if warning else [])
        + lines
    )


def ingredient_line(ingredients: str) -> str:
    """The ingredients in one line, separated by commas: ``3 ovos, 2 xícaras de farinha``.

    Only the ingredients themselves, in the same small letters as the list, never the CONFERIR LISTA
    warning. A recipe in parts keeps them in order and apart:
    ``massa: 3 ovos, 2 xícaras de farinha; recheio: 200 g de queijo``.
    """
    from receitas.domain.names import inline_items, join_line  # one reading for both versions

    return join_line(inline_items(ingredients))


def block_lines(
    ingredients: str,
    warning: bool,
    source_kind: str = 'description',
    bullets: bool = False,
    case: str = 'original',
) -> list[str]:
    """The paragraphs of the ingredient list exactly as written to Word (with the section's case)."""
    from receitas.documents.casing import apply_case

    return [
        line if line in (TRANSCRIPT_LABEL, 'CONFERIR LISTA:') else apply_case(line, case)
        for line in ingredient_block(ingredients, warning, source_kind, bullets=bullets)
    ]


def snapshot(row: dict[str, Any], bullets: bool | None = None, case: str | None = None) -> dict[str, Any]:
    """What the document's list looks like right after creating or updating it.

    ``document_block`` is the exact text of every list paragraph, so a later update can
    tell "unchanged since the program wrote it" from "she edited it in Word".
    """
    bullets = bool(row.get('document_bullets', False) if bullets is None else bullets)
    case = case or row.get('document_case', 'original')
    return {
        # The document gets the cleaned list (see writer.save_document), so that is what is noted.
        'document_block': block_lines(
            clean(row['ingredients']),
            bool(row.get('export_warning')),
            row.get('source_kind', 'description'),
            bullets,
            case,
        ),
        'document_case': case,
        'document_ingredients': row['ingredients'].lower(),
        'document_bullets': bullets,
        'document_warning': bool(row.get('export_warning')),
        'document_source_kind': row.get('source_kind', 'description'),
        'document_dirty': False,
        'document_approved': bool(row.get('approved')),
        'document_extraction_status': row.get('extraction_status', 'review'),
    }


def old_block(row: dict[str, Any]) -> list[str]:
    """The ingredient lines the document had when it was last written by the app."""
    if isinstance(row.get('document_block'), list):
        return list(row['document_block'])
    return ingredient_block(
        row.get('document_ingredients', row['ingredients']),
        row.get('document_warning', row.get('export_warning', False)),
        row.get('document_source_kind', 'description'),
        bullets=row.get('document_bullets', False),
    )


def update_ingredient_section(
    path: Path,
    row: dict[str, Any],
    backup_dir: Path,
    bullets: bool | None = None,
    replace_edits: bool = False,
) -> str:
    """Change only the known ingredient block. Refuse ambiguous or externally edited blocks.

    The surrounding preparation text, author and formatting are not regenerated.
    Save the original before atomic replacement; verify it has not changed during staging.
    ``replace_edits`` is only passed after she chose "Usar a lista nova" for a list she
    had edited in Word; even then only the bookmarked list is replaced, with a backup.
    """
    path = Path(path)
    row = dict(row, ingredients=clean(row.get('ingredients', '')))  # nothing invisible goes in
    if not path.is_file() or path.suffix.lower() != '.docx' or path.is_symlink():
        raise ValueError('Documento original não encontrado ou inválido. Abra a pasta e confira o arquivo.')
    if any((path.parent / name).exists() for name in ('~$' + path.name, '~$' + path.name[2:])):
        raise AppError('document_open', detail='word lock file present')
    original = path.read_bytes()
    digest = hashlib.sha256(original).digest()
    from io import BytesIO

    doc = Document(BytesIO(original))
    before = old_block(row)
    old = bookmarked_block(doc, before, replace_edits=replace_edits)
    if old is None:
        old = heading_block(doc, before)
    # Never delete paragraphs containing tracked edits, fields, pictures or hyperlinks.
    for p in old:
        if any(el.tag.rsplit('}', 1)[-1] not in SAFE_TAGS for el in p._p.iter()):
            raise ValueError(
                'A lista contém formatação especial ou revisões do Word. Atualize manualmente para preservar o conteúdo.'
            )
    if not row['ingredients'].strip():
        raise ValueError('Preencha uma lista válida antes de atualizar.')
    anchor = old[0]
    model = next((p for p in old if is_ingredient(p.text) and p.text.strip() != TRANSCRIPT_LABEL), None)
    if bullets is None:
        bullets = model is not None and _style_name(model) in ('List Bullet', 'List Number')
    plain_style = next(
        (
            p.style
            for p in old
            if _style_name(p) not in ('List Bullet', 'List Number') and is_ingredient(p.text)
        ),
        doc.styles['Normal'],
    )
    marked = any(el.tag == qn('w:bookmarkStart') for el in old[0]._p.iter())
    # Sub-headings inside the list ("para a massa:") keep the section's look too.
    heading = next(
        (
            p
            for p in old
            if p.text.strip()
            and not is_ingredient(p.text)
            and p.text.strip() not in ('CONFERIR LISTA:', TRANSCRIPT_LABEL)
        ),
        None,
    )
    new = []
    for line in block_lines(
        row['ingredients'], False, bullets=bullets, case=row.get('document_case', 'original')
    ):
        if marked and model is not None and is_ingredient(line):
            p = paragraph_of(copy_paragraph(model._p, line), anchor._parent)
            anchor._p.addprevious(p._p)
        elif marked and line.strip() and (heading is not None or model is not None):
            if heading is not None:
                element = copy_paragraph(heading._p, line)
            else:
                assert model is not None
                element = unlisted(copy_paragraph(model._p, line))
            p = paragraph_of(element, anchor._parent)
            anchor._p.addprevious(p._p)
        else:
            p = anchor.insert_paragraph_before(line, style=plain_style)
            apply_ingredient_style(p, line, bullets)
        new.append(p)
    straighten(doc, new)  # a document from an earlier version gets the same alignment
    for p in old:
        p._p.getparent().remove(p._p)
    if marked:
        start = OxmlElement('w:bookmarkStart')
        start.set(qn('w:id'), '0')
        start.set(qn('w:name'), BOOKMARK)
        first = new[0]._p
        first.insert(1 if first.pPr is not None else 0, start)
        end = OxmlElement('w:bookmarkEnd')
        end.set(qn('w:id'), '0')
        new[-1]._p.append(end)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / (path.stem[:80] + '_' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.docx')
    with backup.open('xb') as f:
        f.write(original)
        f.flush()
        os.fsync(f.fileno())
    fd, tmp = tempfile.mkstemp(prefix='.receitas-', suffix='.docx', dir=path.parent)
    os.close(fd)
    try:
        doc.save(tmp)
        with open(tmp, 'rb+') as f:
            os.fsync(f.fileno())
        if hashlib.sha256(path.read_bytes()).digest() != digest:
            raise ValueError(
                'O documento mudou durante a atualização. Feche o Word e tente novamente; a cópia original foi preservada.'
            )
        try:
            os.replace(tmp, path)
        except PermissionError:
            # Windows: Word (or WPS, a sync tool…) holds the file without a "~$" lock file.
            raise AppError('document_open', detail='replace refused') from None
    finally:
        Path(tmp).unlink(missing_ok=True)
    return str(backup)
