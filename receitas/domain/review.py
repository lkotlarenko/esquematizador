"""Review state: when a recipe needs a warning, can be exported, and how to summarise it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from receitas.domain.earlier import active, notice, waiting
from receitas.errors import describe


def needs_warning(recipe: dict[str, Any]) -> bool:
    """Only human approval or a complete source-grounded extraction clears the draft flag."""
    if recipe.get('approved'):
        return False
    return (
        recipe.get('source_kind') == 'transcript'
        or recipe.get('extraction_status', recipe.get('status')) != 'grounded'
        or not all(str(recipe.get(k, '')).strip() for k in ('name', 'channel', 'ingredients'))
    )


def eligible_for_export(recipe: dict[str, Any], automatic: bool = False) -> bool:
    """True when a recipe can become a Word document now: approved, or already read in automatic mode."""
    if recipe.get('file'):
        return False
    if recipe.get('approved'):
        return True
    return automatic and recipe.get('extraction_status', recipe.get('status')) in (
        'grounded',
        'review',
        'error',
    )


# A recipe with no list because YouTube asked for a pause (the review panel offers what to do).
BLOCKED_CARD = (
    'A descrição não tem a lista, e o YouTube não deixou ouvir o vídeo agora. '
    'Tente de novo mais tarde, ou escreva os ingredientes.'
)
NO_LIST = 'Ainda falta a lista de ingredientes.'

# Card badges: three calm, plain-language states plus two "in progress" ones.
READY, LOOK, ATTENTION, QUEUED, WORKING = 'ready', 'look', 'attention', 'queued', 'working'
BADGE_LABELS = {
    READY: 'Pronta',
    LOOK: 'Dê uma olhadinha',
    ATTENTION: 'Precisa de você',
    QUEUED: 'Na fila',
    WORKING: 'Buscando…',
}


@dataclass(frozen=True)
class CardState:
    """What a recipe card shows: its badge kind and a plain explanation."""

    kind: str
    explanation: str

    @property
    def label(self) -> str:
        """The badge text, e.g. "Pronta" or "Dê uma olhadinha"."""
        return BADGE_LABELS[self.kind]


def card_state(row: dict[str, Any], working: bool = False) -> CardState:
    """Badge and one-line explanation shown right on the recipe card."""
    issues = row.get('issues', [])
    if working:
        return CardState(WORKING, 'Lendo a descrição do vídeo…')
    if row.get('document_dirty'):
        return CardState(
            ATTENTION, 'Você mudou a lista. Clique em Atualizar documento para levar a mudança ao Word.'
        )
    if row.get('remote_update_required'):
        return CardState(ATTENTION, 'O documento foi atualizado. Atualize também a cópia no Google Drive.')
    if row.get('status') in ('error', 'save_error', 'upload_error'):
        kind = row.get('error_kind', '')
        if kind:
            return CardState(ATTENTION, describe(kind).short)
        if row['status'] == 'save_error':
            return CardState(ATTENTION, 'Não consegui criar o documento. Toque em Entender o problema.')
        if row['status'] == 'upload_error':
            return CardState(
                ATTENTION, 'O envio ao Google Drive não deu certo. O documento continua no computador.'
            )
        return CardState(ATTENTION, 'A busca não deu certo. Toque em Entender o problema.')
    earlier = active(row)
    if earlier is not None and row.get('status') != 'processing':
        if waiting(earlier):
            return CardState(
                LOOK, notice(earlier) + ' Toque para trazer para hoje ou deixar nas duas listas.'
            )
        return CardState(LOOK, notice(earlier) + ' Toque para abrir a de antes ou fazer de novo hoje.')
    if row.get('status') == 'pending':
        return CardState(QUEUED, 'Esperando a busca começar.')
    if row.get('status') == 'processing':
        return CardState(WORKING, 'Lendo a descrição do vídeo…')
    if row.get('approved') and not row.get('export_warning'):
        if row.get('uploaded'):
            return CardState(READY, 'Documento criado e enviado ao Google Drive.')
        if row.get('file'):
            return CardState(READY, 'Documento criado. Dê dois cliques para abrir.')
        return CardState(READY, 'Conferida por você. Já pode criar o documento.')
    if not row.get('ingredients', '').strip():
        if 'youtube_blocked' in issues:
            return CardState(ATTENTION, BLOCKED_CARD)
        if 'transcript_unavailable' in issues:
            return CardState(
                ATTENTION,
                'Não achei a lista na descrição nem no que foi falado no vídeo. Abra o vídeo e escreva os ingredientes.',
            )
        return CardState(
            ATTENTION, 'Não achei a lista de ingredientes na descrição. Abra o vídeo e escreva a lista.'
        )
    if row.get('source_kind') == 'transcript':
        return CardState(LOOK, 'A lista veio do que foi falado no vídeo. Confira nomes e quantidades.')
    if 'author_comment' in issues and not row.get('file'):
        return CardState(LOOK, 'A lista veio de um comentário do próprio canal. Confira e aprove.')
    if row.get('export_warning') or row.get('extraction_status') == 'review':
        if 'audit_corrected' in issues:
            return CardState(LOOK, 'A segunda leitura ajustou a lista. Compare com a descrição.')
        if 'audit_failed' in issues:
            return CardState(LOOK, 'Não deu para fazer a segunda leitura. Confira a lista com calma.')
        if 'partial' in issues:
            return CardState(LOOK, 'Alguns itens ficaram pela metade. Confira as quantidades.')
        if 'language' in issues:
            return CardState(LOOK, 'Alguns ingredientes estavam em inglês e foram traduzidos. Confira.')
        if 'no_list' in issues:
            return CardState(
                ATTENTION, 'Não achei a lista de ingredientes na descrição. Abra o vídeo e escreva a lista.'
            )
        return CardState(LOOK, 'Dê uma conferida na lista antes de aprovar.')
    if row.get('file'):
        return CardState(READY, 'Documento criado. Dê dois cliques para abrir.')
    return CardState(READY, 'Lista encontrada na descrição. Confira e aprove.')
