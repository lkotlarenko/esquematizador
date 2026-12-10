"""Bulleted and numbered lists that look the same in Word and in Google Docs.

The document model python-docx starts from describes its lists the old way: the indentation lives
only in a one-level numbering definition (with a tab stop from Word 97), reached through the
paragraph style. Word follows that chain for every item. Google Docs' importer doesn't always: once
a line that isn't an item ("Para o recheio:") interrupts the list, it may use its own, wider
indentation for the items after it, so the second part of a recipe sat further right.

Nothing is left to be worked out here: the numbering definition is a modern one, the style repeats
its indentation, and every item says which list, level and indentation it has. All agree.
"""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from docx.document import Document as DocxDocument
    from docx.text.paragraph import Paragraph as DocxParagraph

LEFT = 360  # twips (1/20 pt): the text starts here…
HANGING = 360  # …and the bullet or number this much before it, at the margin
LEVELS = 9  # Word and Google Docs expect nine levels (Tab in a list goes one further in)

LIST_STYLES = {'bullet': 'List Bullet', 'number': 'List Number'}


def _style_num(doc: DocxDocument, style: str) -> int | None:
    """The numbering the list style points to, or None when the document has changed it."""
    try:
        return int(doc.styles[style].element.pPr.numPr.numId.val)
    except (KeyError, AttributeError, TypeError):
        return None


def _indent(props: Any, level: int = 0) -> None:
    """Write the indentation of a list level into a ``w:pPr``."""
    from docx.oxml.ns import qn

    ind = props.get_or_add_ind()
    for name in list(ind.attrib):
        del ind.attrib[name]
    ind.set(qn('w:left'), str(LEFT * (level + 1)))
    ind.set(qn('w:hanging'), str(HANGING))


def _modernise(abstract: Any) -> None:
    """Turn a one-level numbering definition into the nine-level kind, level 0 at the margin."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    kind = abstract.find(qn('w:multiLevelType'))
    if kind is not None:
        kind.set(qn('w:val'), 'hybridMultilevel')
    # The old definition carries the mark of Word's own built-in list; a new one gets its own.
    ident = 0x3E5C0000 + int(abstract.get(qn('w:abstractNumId')))
    for tag, value in (('w:nsid', ident), ('w:tmpl', ident + 0x100)):
        mark = abstract.find(qn(tag))
        if mark is not None:
            mark.set(qn('w:val'), f'{value:08X}')
    first = abstract.find(qn('w:lvl'))
    for level in range(LEVELS):
        lvl = first if level == 0 else deepcopy(first)
        if level:
            lvl.set(qn('w:ilvl'), str(level))
            for linked in lvl.findall(qn('w:pStyle')):
                lvl.remove(linked)  # only the first level belongs to the style
            text = lvl.find(qn('w:lvlText'))
            text.set(qn('w:val'), text.get(qn('w:val')).replace('%1', f'%{level + 1}'))
            abstract.append(lvl)
        props = lvl.find(qn('w:pPr'))
        if props is None:
            props = OxmlElement('w:pPr')
            lvl.find(qn('w:lvlJc')).addnext(props)
        for tabs in props.findall(qn('w:tabs')):
            props.remove(tabs)
        _indent(props, level)


def prepare_lists(doc: DocxDocument) -> None:
    """Make the list styles of a document this program wrote say exactly where items sit.

    A style the person redefined, or numbering that already has several levels, is left alone.
    """
    from docx.oxml.ns import qn

    for style in LIST_STYLES.values():
        num_id = _style_num(doc, style)
        if num_id is None:
            continue
        numbering = doc.part.numbering_part.element
        try:
            abstract_id = numbering.num_having_numId(num_id).abstractNumId.val
        except KeyError:
            continue
        abstract = next(
            (
                a
                for a in numbering.findall(qn('w:abstractNum'))
                if a.get(qn('w:abstractNumId')) == str(abstract_id)
            ),
            None,
        )
        if abstract is None or len(abstract.findall(qn('w:lvl'))) != 1:
            continue
        props = doc.styles[style].element.get_or_add_pPr()
        if props.ind is not None:
            continue  # the person gave the style an indentation of their own
        _modernise(abstract)
        _indent(props)
        props.numPr.get_or_add_ilvl().val = 0


def place_item(doc: DocxDocument, paragraph: DocxParagraph, style: str, num_id: int | None = None) -> None:
    """Give one item its list, its level (the first) and its indentation, all written on it."""
    if num_id is None:
        num_id = _style_num(doc, style)
    props = paragraph._p.get_or_add_pPr()
    if num_id is not None:
        listed = props.get_or_add_numPr()
        listed.get_or_add_ilvl().val = 0
        listed.get_or_add_numId().val = num_id
    _indent(props)


def straighten(doc: DocxDocument, paragraphs: list[DocxParagraph]) -> None:
    """Items of a document made by an earlier version, put in place like a new one's.

    An item whose indentation or level was changed in Word keeps it.
    """
    prepare_lists(doc)
    for p in paragraphs:
        style = p.style.name if p.style is not None else None
        props = p._p.pPr
        if style not in LIST_STYLES.values() or props is None or props.ind is not None:
            continue
        num: Any = props.numPr
        if num is not None and num.ilvl is not None and num.ilvl.val:
            continue
        own = num.numId.val if num is not None and num.numId is not None else None
        place_item(doc, p, str(style), own)
