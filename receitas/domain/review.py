"""Review state: when a recipe needs a warning, can be exported, and how to summarise it."""

import re
import unicodedata

from receitas.storage.files import safe_filename


def needs_warning(recipe):
    """Only human approval or a complete source-grounded extraction clears the draft flag."""
    if recipe.get('approved'):
        return False
    return (
        recipe.get('source_kind') == 'transcript'
        or recipe.get('extraction_status', recipe.get('status')) != 'grounded'
        or not all(str(recipe.get(k, '')).strip() for k in ('name', 'channel', 'ingredients'))
    )


def eligible_for_export(recipe, automatic=False):
    if recipe.get('file'):
        return False
    if recipe.get('approved'):
        return True
    return automatic and recipe.get('extraction_status', recipe.get('status')) in (
        'grounded',
        'review',
        'error',
    )


def keyword_name(name):
    # Keep Portuguese accents in the human-readable keyword display and filename.
    text = unicodedata.normalize('NFC', name).lower().strip()
    text = re.sub(r'[^\w]+', '_', text, flags=re.UNICODE)
    return safe_filename(re.sub(r'_+', '_', text).strip('_')) if text.strip('_') else ''


def warning_summary(row):
    if row.get('document_dirty'):
        return 'Alterações salvas no aplicativo; documento ainda não atualizado.'
    if row.get('remote_update_required'):
        return 'Documento local atualizado; confira a cópia do Google Drive.'
    if row.get('status') in ('save_error', 'upload_error'):
        return (
            'Erro ao salvar o documento.'
            if row['status'] == 'save_error'
            else 'Erro no envio ao Google Drive.'
        )
    if row.get('status') == 'error':
        return 'Não foi possível concluir a busca. Confira os detalhes.'
    if row.get('approved') and not row.get('export_warning'):
        return 'Lista conferida por você.'
    if row.get('status') in ('pending', 'processing'):
        return 'Aguardando busca.' if row['status'] == 'pending' else 'Buscando ingredientes…'
    if not row.get('ingredients', '').strip():
        if 'transcript_unavailable' in row.get('issues', []):
            return 'Sem lista na descrição ou transcrição disponível — abra o vídeo.'
        return 'Sem ingredientes confirmados — abra o vídeo e preencha a lista.'
    if row.get('source_kind') == 'transcript':
        return 'Transcrição do vídeo — confira nomes e quantidades.'
    if row.get('export_warning') or row.get('extraction_status') == 'review':
        codes = row.get('issues', [])
        if 'audit_corrected' in codes:
            return 'O revisor corrigiu a lista — compare com a fonte.'
        if 'audit_failed' in codes:
            return 'Revisão automática indisponível — confira a lista.'
        if 'partial' in codes:
            return 'Trechos parciais ou ambíguos — confira a lista.'
        if 'language' in codes:
            return 'Idioma ajustado — confira a tradução.'
        return 'Lista precisa de conferência — compare com a fonte.'
    return 'Lista localizada na descrição; confira antes de publicar.'
