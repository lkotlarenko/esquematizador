"""Reading one recipe, start to finish, without any window.

    YouTube details ─► first reading of the description ─► (no list?) the channel's own comment
                    ─► (still no list?) captions / audio
                    ─► final checks (glossary, casing, order) ─► the row, ready for review

The window's worker (``ui/workers/search.py``) only runs this in a thread pool and turns the results into
events for the cards. Everything here is plain Python, so it can be tested without Tk.
"""

from __future__ import annotations

import copy
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from receitas.documents.updater import snapshot
from receitas.domain.audit import finish_list
from receitas.domain.names import wants_names
from receitas.domain.sanitize import clean_recipe
from receitas.domain.stats import metrics_for
from receitas.errors import technical_details
from receitas.services import listen
from receitas.services.components import Components
from receitas.services.groq import extract, fill_inline_names
from receitas.services.http import Cancelled, ServiceError, waiting_notice
from receitas.services.youtube import author_comments

# Shown on the card while a service asked us to wait (the recipe is never skipped for that).
WAITING = 'O serviço pediu uma pausa: aguardando para continuar esta receita…'
# Shown while a recipe waits its turn (the AI reads only so much per minute on the free plan).
QUEUED = 'Esperando a vez: o serviço lê algumas receitas por minuto…'
# Back to work after any wait.
READING = 'Lendo a descrição do vídeo…'
# Where the channel's own comment starts, inside the text the review panel shows.
COMMENT_HEADING = '— Comentário do próprio canal —'

Row = dict[str, Any]


def _ignore(*_args: Any) -> None:
    return None


@dataclass
class ReadContext:
    """What every recipe of one search shares."""

    settings: dict[str, Any]
    groq_key: str
    home: Path
    #: Her YouTube key, for the channel's own comment (the official API, never blocked).
    youtube_key: str = ''
    #: Her own variables (Minhas variáveis): a template may show {ingredientes_linha} through one.
    variables: list[dict[str, Any]] = field(default_factory=list)
    cancel: threading.Event = field(default_factory=threading.Event)
    components: Components | None = None
    #: The audio question hasn't been answered yet: mark recipes that would need listening.
    ask_later: bool = False
    #: ``step(video_id, text)``: what is happening right now (shown on the card).
    step: Callable[[str, str], None] = _ignore
    #: ``notice(kind)``: a problem to explain once when the search ends.
    notice: Callable[[str], None] = _ignore
    #: ``report(exception, where)``: write an unexpected problem to the diagnostic log.
    report: Callable[[Exception, str], None] = _ignore


def search_settings(settings: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """The settings one search uses, and whether recipes needing audio should be marked.

    Audio is transcribed only after she said yes once (``auto_transcribe_audio``); until then the
    captions are used and those recipes are marked so the window can ask one time.
    """
    settings = dict(settings)
    ask_later = bool(
        settings.get('transcript_fallback', True)
        and settings.get('listen_videos', True)
        and not settings.get('audio_consent_asked', False)
    )
    settings['listen_videos'] = bool(
        settings.get('listen_videos', True) and settings.get('auto_transcribe_audio', False)
    )
    return settings, ask_later


def _notices(row: Row, ctx: ReadContext) -> Any:
    """What the card says while this recipe waits: a pause the service asked for, or its turn."""
    vid = row['id']
    return waiting_notice(
        lambda seconds: ctx.step(vid, WAITING),
        turn=lambda seconds: ctx.step(vid, QUEUED if seconds else READING),
    )


def read_recipe(row: Row, snippet: dict[str, Any] | None, ctx: ReadContext) -> Row:
    """Read one recipe and update ``row`` in place (also returned).

    Never raises for the expected problems: they end up in ``status``/``error_kind``/``note``,
    and a recipe that already had a list or a document keeps it. A pause (``Cancelled``) puts the
    row back exactly as it was, so the search can resume later.
    """
    previous = copy.deepcopy(row)
    started = time.monotonic()
    try:
        with _notices(row, ctx):
            _read(row, snippet, ctx, previous, started)
    except Cancelled:
        row.clear()
        row.update(previous)
        return row
    except ServiceError as exc:
        kept = bool(previous.get('ingredients') or previous.get('file'))
        if kept:
            row.update(previous)
        row.update(
            status='error',
            error_kind=exc.kind,
            error_detail=technical_details(exc),
            note=str(exc) + (' A lista anterior foi mantida.' if kept else ''),
        )
        if not kept:
            row['approved'] = False
    except Exception as exc:
        ctx.report(exc, 'extração')
        row.update(previous)
        row.update(
            status='error',
            error_kind='unexpected',
            error_detail=technical_details(exc),
            note='Algo deu errado ao ler esta receita.',
        )
    if row['status'] in ('grounded', 'review') and wants_names(ctx.settings, ctx.variables):
        _names(row, ctx)
    if row['status'] in ('grounded', 'review') or (
        row['status'] == 'error' and not (previous.get('ingredients') or previous.get('file'))
    ):
        row['extraction_status'] = row['status']
    return row


def _from_comment(row: Row, snippet: dict[str, Any], first: Row, ctx: ReadContext) -> Row:
    """No list in the description: many channels pin it in a comment of their own.

    The channel's comment goes under the description (with a heading) and is read the usual
    way, so the review panel shows exactly which lines the list came from. Comments by anyone
    else are never read. Anything that goes wrong just leaves the first reading as it was.
    """
    if not ctx.youtube_key:
        return first
    ctx.step(row['id'], 'A descrição não tem a lista. Olhando o comentário do canal…')
    details: list[str] = []
    text = author_comments(row['id'], snippet.get('channelId', ''), ctx.youtube_key, ctx.cancel, details)
    if not text:
        return dict(first, listen_detail='; '.join(details)) if details else first
    description = row['description'].rstrip()
    combined = (description + '\n\n' if description else '') + COMMENT_HEADING + '\n' + text
    try:
        found = extract(dict(row, description=combined), ctx.settings, ctx.groq_key)
    except Cancelled:
        raise
    except ServiceError as exc:
        ctx.report(exc, 'comentário do canal')
        return first
    if not found.get('ingredients', '').strip():
        return first
    row['description'] = combined
    note = 'A lista veio de um comentário do próprio canal. Confira os ingredientes.'
    return dict(
        found,
        issues=sorted(set(found.get('issues', []) + ['author_comment'])),
        note=' | '.join(filter(None, [note, found.get('note', '')])),
    )


def _names(row: Row, ctx: ReadContext) -> None:
    """The names for {ingredientes_linha} (a tiny extra request), so the preview shows them already.
    Optional: if anything goes wrong the reading stays exactly as it is."""
    try:
        with _notices(row, ctx):
            fill_inline_names(row, ctx.groq_key, ctx.cancel)
    except Cancelled:
        pass  # the list was read; the names come with the document
    except Exception as exc:
        ctx.report(exc, 'nomes dos ingredientes')


def _read(row: Row, snippet: dict[str, Any] | None, ctx: ReadContext, previous: Row, started: float) -> None:
    if not snippet:
        raise ServiceError('video_unavailable')
    row.update(
        channel=snippet.get('channelTitle', ''),
        description=snippet.get('description', ''),
        video_title=snippet.get('title', ''),
        source_kind='description',
        transcript='',
        issues=[],
        error_kind='',
        error_detail='',
        listen_detail='',
    )
    if not row['name']:
        row['name'] = row['video_title']
    settings = ctx.settings
    result = extract(row, settings, ctx.groq_key)
    if not result.get('ingredients', '').strip() and settings.get('author_comment', True):
        result = _from_comment(row, snippet, result, ctx)
    row['audio_offer'] = bool(ctx.ask_later and not result.get('ingredients', '').strip())
    video_id = row['id']
    result = listen.fallback(
        dict(row, duration=snippet.get('duration', '')),
        result,
        settings,
        ctx.groq_key,
        step=lambda text: ctx.step(video_id, text),
        components=ctx.components,
        home=ctx.home,
        cancel=ctx.cancel,
    )
    for kind in result.pop('listen_problems', []):
        ctx.notice(kind)
    source = result.get('transcript') if result.get('source_kind') == 'transcript' else row['description']
    result = finish_list(result, settings, source or '')
    if not result['ingredients'] and previous.get('ingredients'):
        raise ServiceError(
            'bad_response',
            detail='re-extraction empty',
            message='A nova busca não achou ingredientes, então mantive a lista anterior.',
        )
    row.update(result)
    clean_recipe(row)  # nothing invisible from the video or the AI reaches the review or the document
    row['metrics'] = metrics_for(row, time.monotonic() - started)
    if not row['channel'] or not row['name']:
        row['status'] = 'review'
        row['note'] += ' | Falta o nome da receita ou do canal.'
    row['extraction_status'] = row['status']
    if previous.get('file'):
        # Re-reading is only a proposed edit when a document exists: the exported version stays
        # addressable and is never overwritten here.
        if 'document_ingredients' not in previous:
            row.update(snapshot(previous))
        row.update(
            approved=False,
            document_dirty=True,
            status='uploaded' if previous.get('uploaded') else 'saved',
        )
        row['note'] += ' | A nova busca terminou. Confira e clique em Atualizar documento para levar ao Word.'
    else:
        row.update(
            approved=False,
            file='',
            uploaded='',
            export_warning=False,
            document_dirty=False,
            remote_update_required=False,
        )
