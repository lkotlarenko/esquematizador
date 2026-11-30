"""Editorial naming, stable warning summaries and safe in-place ingredient updates."""

import hashlib
import os
import tempfile
from datetime import datetime
from pathlib import Path

from docx import Document

from receitas.documents.formatting import apply_ingredient_style, ingredient_text, is_ingredient
from receitas.storage.files import xml_safe

TRANSCRIPT_LABEL = 'Fonte: transcrição do vídeo — confira as quantidades e os ingredientes.'


def ingredient_block(ingredients, warning, source_kind='description', bullets=False):
    lines = ingredients.lower().split('\n')
    if bullets:
        lines = [ingredient_text(line) for line in lines]
    return (
        ([TRANSCRIPT_LABEL] if warning and source_kind == 'transcript' else [])
        + (['CONFERIR LISTA:'] if warning else [])
        + lines
    )


def snapshot(row, bullets=None):
    return {
        'document_ingredients': row['ingredients'].lower(),
        'document_bullets': bool(row.get('document_bullets', False) if bullets is None else bullets),
        'document_warning': bool(row.get('export_warning')),
        'document_source_kind': row.get('source_kind', 'description'),
        'document_dirty': False,
        'document_approved': bool(row.get('approved')),
        'document_extraction_status': row.get('extraction_status', 'review'),
    }


def old_block(row):
    return ingredient_block(
        row.get('document_ingredients', row['ingredients']),
        row.get('document_warning', row.get('export_warning', False)),
        row.get('document_source_kind', 'description'),
        bullets=row.get('document_bullets', False),
    )


def update_ingredient_section(path, row, backup_dir, bullets=None):
    """Change only the known ingredient block. Refuse ambiguous or externally edited blocks.

    The surrounding preparation text, author and formatting are not regenerated.
    Save the original before atomic replacement; verify it has not changed during staging.
    """
    path = Path(path)
    if not path.is_file() or path.suffix.lower() != '.docx' or path.is_symlink():
        raise ValueError('Documento original não encontrado ou inválido. Abra a pasta e confira o arquivo.')
    if any((path.parent / name).exists() for name in ('~$' + path.name, '~$' + path.name[2:])):
        raise ValueError('O documento parece estar aberto no Word. Feche-o antes de atualizar.')
    original = path.read_bytes()
    digest = hashlib.sha256(original).digest()
    from io import BytesIO

    doc = Document(BytesIO(original))
    paragraphs = doc.paragraphs
    texts = [p.text for p in paragraphs]
    before = old_block(row)
    # Standard generated template has an ingredient heading, blank line, then list.
    # For customized templates require an unambiguous exact block with both anchors.
    starts = []
    for i in range(1, len(texts) - len(before)):
        if texts[i : i + len(before)] != before:
            continue
        preceding = next((x for x in reversed(texts[:i]) if x.strip()), '')
        following = next((x for x in texts[i + len(before) :] if x.strip()), '')
        if preceding.lower().startswith('ingredientes') and following.lower().startswith('modo de preparo'):
            starts.append(i)
    if len(starts) != 1:
        raise ValueError(
            'A seção de ingredientes mudou no Word ou o modelo é diferente. Nenhum arquivo foi substituído. Abra o documento e copie a lista corrigida manualmente.'
        )
    i = starts[0]
    old = paragraphs[i : i + len(before)]
    # Never delete paragraphs containing tracked edits, fields, pictures or hyperlinks.
    for p in old:
        if any(
            el.tag.rsplit('}', 1)[-1]
            not in (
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
            )
            for el in p._p.iter()
        ):
            raise ValueError(
                'A lista contém formatação especial ou revisões do Word. Atualize manualmente para preservar o conteúdo.'
            )
    if not row['ingredients'].strip() or xml_safe(row['ingredients']) != row['ingredients']:
        raise ValueError('Preencha uma lista válida antes de atualizar.')
    anchor = old[0]
    if bullets is None:
        bullets = any(p.style.name == 'List Bullet' for p in old)
    plain_style = next(
        (p.style for p in old if p.style.name != 'List Bullet' and is_ingredient(p.text)),
        doc.styles['Normal'],
    )
    for line in ingredient_block(row['ingredients'], False, bullets=bullets):
        p = anchor.insert_paragraph_before(line, style=plain_style)
        apply_ingredient_style(p, line, bullets)
    for p in old:
        p._p.getparent().remove(p._p)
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
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return str(backup)
