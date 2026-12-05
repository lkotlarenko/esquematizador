"""When a description has no ingredient list: read the captions and listen to the video.

Flow (each step can fail without stopping the recipe)::

    captions (YouTube)  ─┐
                          ├─► numbered "fala"/"legenda" lines ─► budget ─► first reading ─► Qwen check
    audio → Whisper     ─┘

The audio is the smallest audio-only stream YouTube offers (no conversion, no ffmpeg), sent to
Groq's Whisper and deleted right after. Only one recipe listens at a time, so a long video never
holds up the others for long nor spends the whole minute's allowance.
"""

from __future__ import annotations

import re
import subprocess
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any

from receitas.domain.sanitize import clean_line
from receitas.domain.spoken import budget_sources
from receitas.errors import AppError
from receitas.services.http import Cancelled, ServiceError, carry, request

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
    text = '\n'.join(output[-30:]).lower()
    if 'not a bot' in text or 'confirm you' in text:
        raise AppError('youtube_blocked', detail='yt-dlp: bot check')
    if 'max-filesize' in text or 'larger than max' in text:
        raise AppError('audio_too_long', detail='audio larger than the limit')
    if code != 0 or path is None or not path.is_file():
        if any(w in text for w in ('private video', 'video unavailable', 'sign in', 'age', 'members-only')):
            raise AppError('audio_unavailable', detail=f'yt-dlp exit {code}')
        raise AppError('audio_failed', detail=f'yt-dlp exit {code}')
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


def caption_lines(video_id: str) -> dict[int, str]:
    """Captions as numbered lines, or raises TranscriptUnavailable with a plain reason."""
    from receitas.services.transcript import fetch_transcript

    text = fetch_transcript(video_id)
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
) -> Path:
    """Download the audio; if a piece turns out to be broken, repair it once and try again.

    The pieces are refreshed here, at most every few days, while the search she started needs
    them (never in the background on their own)."""
    if hasattr(components, 'update'):
        if step and components.update_due():
            step('Conferindo as peças para ouvir os vídeos…')
        components.update()  # never raises; does nothing when not due
    try:
        return download_audio(video_id, components, folder, cancel, progress)
    except AppError as exc:
        if exc.kind not in ('components_failed', 'audio_failed') or not hasattr(components, 'heal'):
            raise
        original = exc
    if step:
        step('Arrumando as peças para ouvir os vídeos…')
    if not components.heal(cancel=cancel, recheck=True):
        raise original
    return download_audio(video_id, components, folder, cancel, progress)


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
    """The list from captions and/or the video's audio when the description had none.

    ``audio`` replaces download+Whisper in tests; ``step(text)`` shows progress in the app.
    """
    from receitas.services import groq
    from receitas.services.transcript import TranscriptUnavailable

    if initial.get('ingredients', '').strip() or not settings.get('transcript_fallback', True) or not key:
        return initial
    step = step or (lambda text: None)
    notes: list[str] = []
    problems: list[str] = []
    listen = settings.get('listen_videos', True) and (
        audio is not None or (components and components.ready())
    )
    minutes = duration_minutes(recipe.get('duration', ''))
    if listen and minutes is not None and minutes > MAX_MINUTES:
        listen = False
        notes.append(
            f'O vídeo tem mais de {MAX_MINUTES} minutos, então não ouvi o áudio; usei só as legendas.'
        )

    def get_captions() -> dict[int, str]:
        try:
            return caption_lines(recipe['id'])
        except TranscriptUnavailable as exc:
            notes.append(str(exc))
            if getattr(exc, 'blocked', False):
                problems.append('youtube_blocked')
            return {}

    def get_audio() -> dict[int, str]:
        if audio is not None:
            return audio(recipe)
        with AUDIO_LANE:
            path = None
            try:
                assert components is not None and home is not None  # listening needs both
                step('Baixando o áudio do vídeo…')
                path = download_with_repair(
                    recipe['id'],
                    components,
                    Path(home) / TEMP,
                    cancel,
                    progress_steps(step),
                    step,
                )
                step('Escrevendo o que foi falado…')
                return transcribe(path, key, cancel)
            finally:
                if path is not None:
                    Path(path).unlink(missing_ok=True)

    step(
        'A descrição não tem a lista. Procurando nas legendas…'
        if not listen
        else 'Ouvindo o vídeo (pode levar um minutinho)…'
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        # Both helpers share this recipe's waiting notice and patience (http.carry).
        captions_job = pool.submit(carry(get_captions))
        audio_job = pool.submit(carry(get_audio)) if listen else None
        legenda = captions_job.result()
        fala = {}
        if audio_job is not None:
            try:
                fala = audio_job.result()
            except Cancelled:
                raise
            except (AppError, OSError) as exc:
                said = str(exc) if isinstance(exc, AppError) else 'Não consegui ouvir o vídeo.'
                notes.append(said + (' Usei só as legendas.' if legenda else ''))
                if isinstance(exc, AppError) and (
                    exc.kind.startswith('components_') or exc.kind == 'youtube_blocked'
                ):
                    problems.append(exc.kind)  # the app explains these once per search
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    sources = {name: lines for name, lines in (('fala', fala), ('legenda', legenda)) if lines}
    if not sources:
        return dict(flagged(initial, *notes), listen_problems=sorted(set(problems)))
    sources, trimmed, fits = budget_sources(sources)
    if not fits:
        return flagged(
            initial, 'O vídeo é longo demais para ler inteiro. Confira os ingredientes no vídeo.', *notes
        )
    step('Comparando a fala com as legendas…' if len(sources) == 2 else 'Lendo o que foi falado…')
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
        return flagged(initial, 'A leitura do que foi falado falhou: ' + str(exc), *notes)
    text, where = display_text(sources)
    evidence = [
        dict(e, line=where.get((e['source'], e['line']), 0), source_line=e['line'])
        for e in result['evidence']
    ]
    used = ' e '.join(
        {'fala': 'no que foi dito no vídeo', 'legenda': 'na legenda'}[name]
        for name in ('fala', 'legenda')
        if name in sources
    )
    if result['evidence']:
        notes.insert(0, f'Lista tirada {used}. Confira todos os ingredientes e quantidades.')
    if trimmed:
        notes.append('O vídeo é longo: li só os trechos que falam de ingredientes.')
    result.pop('errors', None)
    return dict(
        result,
        listen_problems=sorted(set(problems)),
        evidence=evidence,
        status='review',
        source_kind='transcript',
        transcript=text,
        issues=sorted(set(result.get('issues', []) + ['transcript'])),
        note=' | '.join(filter(None, notes + [result.get('note', '')])),
    )
