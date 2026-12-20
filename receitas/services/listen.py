"""When neither the description nor the channel's comment has a list: captions, then the audio.

Flow (each stage can fail without stopping the recipe; the first one with a list wins)::

    stage 3: Brazilian Portuguese captions ─► numbered "legenda" lines ─┐
                       (no list?)                                        ├─► budget ─► first reading ─► check
    stage 4: audio → Whisper ──────────────► numbered "fala" lines ─────┘

The audio is the smallest audio-only stream YouTube offers (no conversion, no ffmpeg), sent to
Groq's Whisper and deleted right after. Only one recipe listens at a time, so a long video never
holds up the others for long nor spends the whole minute's allowance.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any

from receitas.domain.sanitize import clean_line
from receitas.domain.spoken import budget_sources
from receitas.errors import AppError
from receitas.services.http import Cancelled, ServiceError, request
from receitas.services.pace import YOUTUBE

if TYPE_CHECKING:
    from receitas.services.components import Components

WHISPER_MODEL = 'whisper-large-v3'


WHISPER_URL = 'https://api.groq.com/openai/v1/audio/transcriptions'


MAX_AUDIO_BYTES = 24 * 1024 * 1024  # Groq free plan: 25 MB per file


MAX_MINUTES = 90


TEMP = 'audio-temp'


NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


# Spelling help for Whisper (≤ 224 tokens): kitchen words said in Brazilian videos.
WHISPER_PROMPT = (
    'Receita em português do Brasil. Ingredientes: xícara, xícaras, colher de sopa, colher de chá, '
    'gramas, quilo, mililitros, litro, pitada, a gosto, ovos, farinha de trigo, açúcar, fermento, '
    'manteiga, óleo, azeite, leite condensado, creme de leite, polvilho, fubá, maisena.'
)


AUDIO_LANE = threading.Lock()

# yt-dlp's options beyond the basics: no streaming playlists (only the plain audio file is used,
# so asking for them is one visit to YouTube less), and a short pause between its own visits.
POLITE = ('--extractor-args', 'youtube:skip=hls', '--sleep-requests', '0.5')

REFUSED_WAIT_S = 4.0  # a one-off "forbidden" from YouTube's video servers: wait, then try once more

# What yt-dlp's ERROR lines say, by meaning. Only checked when the download really failed: a
# successful download may print warnings about other ways it tried first.
_BOT = re.compile(r"not\sa\sbot|confirm\syou(?:’|')re\snot|confirm\sthat\syou\sare\snot")
_TOO_MANY = re.compile(r'http\serror\s429|too\smany\srequests')
_AGE = re.compile(r'confirm\syour\sage|age[-\s]restricted|inappropriate\sfor\ssome\susers')
_UNAVAILABLE = re.compile(
    r'private\svideo|video\sunavailable|this\svideo\sis\sunavailable|members-only|join\sthis\schannel'
    r'|has\sbeen\sremoved|not\savailable\sin\syour\scountry|premieres\sin|live\sevent\swill\sbegin'
)
_REFUSED = re.compile(r'http\serror\s403|forbidden')
_OUTDATED = re.compile(
    r'unable\sto\sextract|nsig|signature|requested\sformat\sis\snot\savailable|no\svideo\sformats\sfound'
    r'|precondition\scheck\sfailed|please\sreport\sthis\sissue|unsupported\surl'
)
_ERROR_URL = re.compile(r'https?://\S+')


def ytdlp_problem(lines: list[str], code: int) -> AppError:
    """What a failed yt-dlp run means (pure: tested with real messages).

    Only a robot check or "too many requests" is a pause for the whole connection
    (``youtube_blocked``); everything else is about this one video or about yt-dlp itself.
    """
    errors = [line for line in lines if line.lstrip().upper().startswith('ERROR')]
    said = '\n'.join(errors or lines[-5:]).lower()
    # The reason kept for "Copiar detalhes": the error itself, without addresses (they carry the
    # connection's IP) or folders.
    reason = _ERROR_URL.sub('<link>', (errors or ['(sem mensagem)'])[-1].strip())[:200]
    detail = f'yt-dlp exit {code}: {reason}'
    if _BOT.search(said):
        return AppError('youtube_blocked', detail=detail)
    if _TOO_MANY.search(said):
        return AppError('youtube_blocked', detail=detail)
    if re.search(r'max-filesize|larger\sthan\smax', said):
        return AppError('audio_too_long', detail=detail)
    if _AGE.search(said):
        return AppError('audio_unavailable', detail=detail, message=AGE_MESSAGE)
    if _UNAVAILABLE.search(said):
        return AppError('audio_unavailable', detail=detail)
    if _REFUSED.search(said):
        return AppError('audio_refused', detail=detail)
    if _OUTDATED.search(said):
        return AppError('audio_failed', detail=detail + ' [outdated?]')
    return AppError('audio_failed', detail=detail)


AGE_MESSAGE = 'Este vídeo tem restrição de idade, e o YouTube não deixa programas ouvirem ele.'


def duration_minutes(iso: str) -> float | None:
    """YouTube's ISO 8601 duration ('PT1H2M3S') in minutes, or None."""
    match = re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', iso or '')
    if not match or not any(match.groups()):
        return None
    d, h, m, s = (int(x or 0) for x in match.groups())
    total = d * 1440 + h * 60 + m + s / 60
    return total or None  # live videos report "P0D": length unknown


def prune_temp(home: Path) -> None:
    """Remove audio left behind by an earlier run."""
    folder = Path(home) / TEMP
    if folder.is_dir():
        for path in folder.iterdir():
            try:
                path.unlink()
            except OSError:
                pass


def download_audio(
    video_id: str,
    components: Components,
    folder: Path,
    cancel: Event | None = None,
    progress: Callable[..., Any] | None = None,
    run: Callable[..., Any] = subprocess.Popen,
) -> Path:
    """Save the smallest audio-only stream of the video; returns its path. Raises AppError."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    command = [
        str(components.ytdlp),
        '--no-config',
        '--no-playlist',
        '--no-part',
        '--newline',
        *POLITE,
        '--js-runtimes',
        f'deno:{components.deno}',
        '-f',
        'wa[ext=m4a]/wa[ext=webm]/wa',
        '--max-filesize',
        str(MAX_AUDIO_BYTES),
        '-o',
        str(folder / f'{video_id}.%(ext)s'),
        '--print',
        'after_move:filepath',
        f'https://www.youtube.com/watch?v={video_id}',
    ]
    try:
        process = run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding='utf-8',
            errors='replace',
            creationflags=NO_WINDOW,
        )
    except PermissionError:
        raise AppError('components_blocked', detail='yt-dlp could not start') from None
    except OSError as exc:
        raise AppError('components_failed', detail=f'yt-dlp: {type(exc).__name__}') from None
    output, path = [], None
    try:
        for line in process.stdout:
            if cancel is not None and cancel.is_set():
                process.kill()
                raise Cancelled()
            line = line.strip()
            output.append(line)
            match = re.search(r'\[download\]\s+(\d+(?:\.\d+)?)%', line)
            if match and progress:
                progress(float(match.group(1)))
            if line and Path(line).suffix and Path(line).parent == folder:
                path = Path(line)
        code = process.wait()
    finally:
        if process.poll() is None:
            process.kill()
    if code != 0 or path is None or not path.is_file():
        raise ytdlp_problem(output, code)
    if path.stat().st_size > MAX_AUDIO_BYTES:
        path.unlink(missing_ok=True)
        raise AppError('audio_too_long', detail='audio larger than the limit')
    return path


def transcribe(path: str | Path, key: str, cancel: Event | None = None) -> dict[int, str]:
    """Groq Whisper; returns numbered lines {n: text} of the useful segments."""
    data = Path(path).read_bytes()
    mime = {'.m4a': 'audio/mp4', '.webm': 'audio/webm', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg'}.get(
        Path(path).suffix.lower(), 'application/octet-stream'
    )
    reply = request(
        'POST',
        WHISPER_URL,
        cancel=cancel,
        headers={'Authorization': 'Bearer ' + key},
        files={'file': (Path(path).name, data, mime)},
        data={
            'model': WHISPER_MODEL,
            'language': 'pt',
            'temperature': '0',
            'response_format': 'verbose_json',
            'prompt': WHISPER_PROMPT,
        },
    )
    return segment_lines(reply)


# Lines Whisper is known to invent over silence or music (credits and outros from subtitle files).
HALLUCINATIONS = re.compile(
    r'(?:legendas?\s+(?:por|pela|feitas?)|legendado\s+por|tradu[cç][aã]o\s+(?:por|e\s+legendas)|'
    r'transcri[cç][aã]o\s+(?:por|feita)|amara\.org|obrigad[oa]\s+por\s+assistir|'
    r'subt[ií]tulos?\s+(?:por|realizados))',
    re.I,
)


def segment_lines(reply: dict[str, Any]) -> dict[int, str]:
    """Keep real speech: drop silence/music guesses and repetition loops Whisper sometimes makes."""
    if not isinstance(reply, dict):
        raise ServiceError('bad_response', detail='whisper reply')
    segments = reply.get('segments')
    if not isinstance(segments, list):
        text = str(reply.get('text', '')).strip()
        return {1: text} if text and not HALLUCINATIONS.search(text) else {}
    lines, n = {}, 0
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        text = clean_line(seg.get('text', ''))
        if not text:
            continue
        if (
            float(seg.get('no_speech_prob', 0) or 0) > 0.6
            or float(seg.get('compression_ratio', 0) or 0) > 2.4
        ):
            continue
        if HALLUCINATIONS.search(text):
            continue  # e.g. "Legendas por …" on a silent or music-only stretch
        n += 1
        lines[n] = text
    return lines


def caption_lines(video_id: str, cancel: Event | None = None) -> dict[int, str]:
    """Captions as numbered lines, or raises TranscriptUnavailable with a plain reason."""
    from receitas.services.transcript import fetch_transcript

    text = fetch_transcript(video_id, cancel)
    return {i: line for i, line in enumerate((x for x in text.splitlines() if x.strip()), 1)}


def display_text(sources: dict[str, Any]) -> tuple[str, dict[tuple[str, int], int]]:
    """What the review panel shows, and where each (source, line) landed in it."""
    rows: list[str] = []
    where: dict[tuple[str, int], int] = {}
    titles = {'fala': '— O que foi dito no vídeo —', 'legenda': '— Legenda do vídeo —'}
    for name in ('fala', 'legenda'):
        lines = sources.get(name) or {}
        if not lines:
            continue
        if rows:
            rows.append('')
        rows.append(titles[name])
        for n in sorted(lines):
            rows.append(lines[n])
            where[(name, n)] = len(rows)
    return '\n'.join(rows), where


def flagged(initial: dict[str, Any], *notes: str, issue: str = 'transcript_unavailable') -> dict[str, Any]:
    """The result marked for review, with notes added and the issue recorded."""
    return dict(
        initial,
        status='review',
        issues=initial.get('issues', []) + [issue],
        note=' | '.join(filter(None, [initial.get('note', ''), *notes])),
    )


def _blocked_or_not(result: dict[str, Any], problems: list[str], details: list[str]) -> dict[str, Any]:
    """No list in the end: say whether YouTube's pause is why (the card then offers a new try)."""
    blocked = 'youtube_blocked' in problems
    issues = result.get('issues', []) + (['youtube_blocked'] if blocked else [])
    return dict(
        result,
        issues=sorted(set(issues)),
        listen_problems=sorted(set(problems)),
        listen_detail='; '.join(details),
    )


def progress_steps(step: Callable[..., Any], every: int = 5) -> Callable[..., Any]:
    """Download percentages for the card, only in whole steps of ``every`` % (no flood of updates)."""
    shown = [-every]

    def report(pct: float) -> None:
        value = int(pct) // every * every
        if value >= shown[0] + every:
            shown[0] = value
            step(f'Baixando o áudio do vídeo… {value}%')

    return report


def download_with_repair(
    video_id: str,
    components: Components,
    folder: Path,
    cancel: Event | None = None,
    progress: Callable[..., Any] | None = None,
    step: Callable[..., Any] | None = None,
    sleep: Callable[[float], object] | None = None,
) -> Path:
    """Download the audio, politely, with at most one more try for a problem that a try can fix.

    * a piece that turns out to be broken is repaired once;
    * signs that yt-dlp is out of date (YouTube changed) look for a newer yt-dlp right away;
    * a one-off "forbidden" from YouTube's video servers is tried again after a short pause;
    * a robot check or "too many requests" is never insisted on: the rest of the search leaves
      YouTube's pages alone (``pace.YOUTUBE``).

    The pieces are refreshed here, at most every few days, while the search she started needs
    them (never in the background on their own)."""
    if YOUTUBE.blocked():
        raise AppError('youtube_blocked', detail='audio: skipped, ' + YOUTUBE.blocked())
    if hasattr(components, 'update'):
        if step and components.update_due():
            step('Conferindo as peças para ouvir os vídeos…')
        components.update()  # never raises; does nothing when not due

    def attempt() -> Path:
        with YOUTUBE.turn(cancel):
            if YOUTUBE.blocked():  # the pause came while this one waited for its turn
                raise AppError('youtube_blocked', detail='audio: skipped, ' + YOUTUBE.blocked())
            return download_audio(video_id, components, folder, cancel, progress)

    try:
        return attempt()
    except AppError as exc:
        if exc.kind == 'youtube_blocked':
            YOUTUBE.block(exc.detail)
            raise
        if exc.kind == 'audio_refused':
            if step:
                step('O YouTube demorou a entregar o áudio. Tentando mais uma vez…')
            if cancel is not None:
                if cancel.wait(REFUSED_WAIT_S):
                    raise Cancelled() from None
            else:
                (sleep or time.sleep)(REFUSED_WAIT_S)
            return _last_try(attempt, exc)
        if exc.kind == 'audio_failed' and '[outdated?]' in exc.detail and hasattr(components, 'refresh'):
            if step:
                step('Atualizando a peça que ouve os vídeos…')
            if components.refresh():
                return _last_try(attempt, exc)
            raise
        if exc.kind not in ('components_failed', 'audio_failed') or not hasattr(components, 'heal'):
            raise
        original = exc
    if step:
        step('Arrumando as peças para ouvir os vídeos…')
    if not components.heal(cancel=cancel, recheck=True):
        raise original
    return _last_try(attempt, original)


def _last_try(attempt: Callable[[], Path], first: AppError) -> Path:
    """The one extra try: a block still stops the search's visits; another refusal is explained."""
    try:
        return attempt()
    except AppError as exc:
        if exc.kind == 'youtube_blocked':
            YOUTUBE.block(exc.detail)
        if exc.kind == 'audio_refused':
            raise AppError('audio_failed', detail=f'{first.detail} | {exc.detail}') from None
        raise


def fallback(
    recipe: dict[str, Any],
    initial: dict[str, Any],
    settings: dict[str, Any],
    key: str,
    step: Callable[..., Any] | None = None,
    components: Components | None = None,
    home: Path | None = None,
    cancel: Event | None = None,
    audio: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Stages 3 and 4 of a recipe, one after the other, when the description and the channel's
    comment had no list: the video's Brazilian Portuguese captions, then (only if those had no
    list) the video's audio. The first stage that finds a list wins; the next is never asked.

    ``audio`` replaces download+Whisper in tests; ``step(text)`` shows progress in the app.
    """
    from receitas.services.transcript import TranscriptUnavailable

    if initial.get('ingredients', '').strip() or not settings.get('transcript_fallback', True) or not key:
        return initial
    step = step or (lambda text: None)
    notes: list[str] = []
    problems: list[str] = []
    # Short technical reasons, for "Copiar detalhes" (the comment step's comes first, if any).
    details: list[str] = [initial['listen_detail']] if initial.get('listen_detail') else []
    listen = settings.get('listen_videos', True) and (
        audio is not None or (components and components.ready())
    )
    minutes = duration_minutes(recipe.get('duration', ''))
    if listen and minutes is not None and minutes > MAX_MINUTES:
        listen = False
        notes.append(f'O vídeo tem mais de {MAX_MINUTES} minutos, então não ouvi o áudio.')
    read_text: list[dict[str, Any]] = []  # the last words read without a list (shown for review)

    def heard(sources: dict[str, dict[int, str]]) -> dict[str, Any] | None:
        result = _read_spoken(recipe, sources, settings, key, step, notes)
        if result is None:
            return None
        if result['evidence']:
            return result
        read_text.append(result)
        return None

    # Stage 3: captions, only a real Brazilian Portuguese track (services/transcript.py).
    step('A descrição não tem a lista. Procurando nas legendas em português…')
    try:
        legenda = caption_lines(recipe['id'], cancel)
    except TranscriptUnavailable as exc:
        legenda = {}
        notes.append(str(exc))
        if getattr(exc, 'detail', ''):
            details.append(exc.detail)
        if getattr(exc, 'blocked', False):
            problems.append('youtube_blocked')
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    found = heard({'legenda': legenda}) if legenda else None
    if found is not None:
        return _finished(found, 'captions', notes, problems, details)
    if legenda and listen:
        notes.append('As legendas não falavam dos ingredientes, então ouvi o vídeo.')

    # Stage 4: the audio, last of all (one video at a time, politely: ``AUDIO_LANE``).
    if listen:
        step('Ouvindo o vídeo (pode levar um minutinho)…')
        try:
            fala = (
                audio(recipe) if audio is not None else _listen(recipe, key, components, home, cancel, step)
            )
        except Cancelled:
            raise
        except (AppError, OSError) as exc:
            fala = {}
            notes.append(str(exc) if isinstance(exc, AppError) else 'Não consegui ouvir o vídeo.')
            details.append(exc.detail if isinstance(exc, AppError) else f'audio: {type(exc).__name__}')
            if isinstance(exc, AppError) and (
                exc.kind.startswith('components_') or exc.kind == 'youtube_blocked'
            ):
                problems.append(exc.kind)  # the app explains these once per search
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        found = heard({'fala': fala}) if fala else None
        if found is not None:
            return _finished(found, 'audio', notes, problems, details)
    if read_text:
        # Words were read but held no list: the panel shows them, so she can write it herself.
        last = read_text[-1]
        return _blocked_or_not(
            dict(last, note=' | '.join(filter(None, notes + [last.get('note', '')]))), problems, details
        )
    return _blocked_or_not(flagged(initial, *notes), problems, details)


def _listen(
    recipe: dict[str, Any],
    key: str,
    components: Components | None,
    home: Path | None,
    cancel: Event | None,
    step: Callable[..., Any],
) -> dict[int, str]:
    """Download the audio (serialized: ``AUDIO_LANE``), transcribe it with Whisper, delete it."""
    with AUDIO_LANE:
        path = None
        try:
            assert components is not None and home is not None  # listening needs both
            step('Baixando o áudio do vídeo…')
            path = download_with_repair(
                recipe['id'], components, Path(home) / TEMP, cancel, progress_steps(step), step
            )
            step('Escrevendo o que foi falado…')
            return transcribe(path, key, cancel)
        finally:
            if path is not None:
                Path(path).unlink(missing_ok=True)


# Where the list came from, for the note on the card (the review panel says it too).
SPOKEN_FROM = {'legenda': 'das legendas do vídeo', 'fala': 'do áudio do vídeo'}


def _read_spoken(
    recipe: dict[str, Any],
    sources: dict[str, dict[int, str]],
    settings: dict[str, Any],
    key: str,
    step: Callable[..., Any],
    notes: list[str],
) -> dict[str, Any] | None:
    """One spoken source through the same reading as always (first reading, then the check).

    Returns the reading (its list may be empty), or None when it couldn't be read; the reason is
    added to ``notes``. Never raises for a service problem: the next stage may still find the list.
    """
    from receitas.services import groq

    sources, trimmed, fits = budget_sources(sources)
    if not fits:
        notes.append('O vídeo é longo demais para ler inteiro.')
        return None
    name = next(iter(sources))
    step('Lendo as legendas…' if name == 'legenda' else 'Lendo o que foi falado…')
    try:
        first = groq.spoken_select(recipe, sources, settings, key)
        result = first
        if first['evidence'] and settings.get('cleanup_pass', True):
            step('Conferindo a lista…')
            try:
                result = groq.spoken_audit(recipe, sources, first, settings, key)
            except Cancelled:
                raise
            except ServiceError as exc:
                result = dict(
                    first,
                    note=' | '.join(
                        filter(None, [first['note'], 'Não deu para fazer a segunda leitura: ' + str(exc)])
                    ),
                )
    except Cancelled:
        raise
    except ServiceError as exc:
        notes.append('A leitura do que foi falado falhou: ' + str(exc))
        return None
    text, where = display_text(sources)
    evidence = [
        dict(e, line=where.get((e['source'], e['line']), 0), source_line=e['line'])
        for e in result['evidence']
    ]
    extra = []
    if evidence:
        extra.append(f'Lista tirada {SPOKEN_FROM[name]}. Confira todos os ingredientes e quantidades.')
    if trimmed:
        extra.append('O vídeo é longo: li só os trechos que falam de ingredientes.')
    result = {k: v for k, v in result.items() if k != 'errors'}
    return dict(
        result,
        evidence=evidence,
        status='review',
        source_kind='transcript',
        transcript=text,
        issues=sorted(set(result.get('issues', []) + ['transcript'])),
        note=' | '.join(filter(None, extra + [result.get('note', '')])),
    )


def _finished(
    result: dict[str, Any], source: str, notes: list[str], problems: list[str], details: list[str]
) -> dict[str, Any]:
    """A stage found the list: say where it came from; a pause YouTube asked for is only a note now."""
    kept = [n for n in notes if n not in (result.get('note') or '')]
    return dict(
        result,
        list_source=source,
        listen_problems=sorted({p for p in problems if p != 'youtube_blocked'}),
        listen_detail='; '.join(details),
        note=' | '.join(filter(None, [result.get('note', ''), *kept])),
    )
