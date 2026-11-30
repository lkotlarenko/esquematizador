"""Listening to videos without a list: speech rules, the pipeline's failure matrix, audio, pieces."""

import hashlib
import io
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from receitas.config.defaults import DEFAULTS
from receitas.domain import spoken
from receitas.errors import AppError
from receitas.services import components as comp
from receitas.services import listen
from receitas.services.http import Cancelled, ServiceError
from receitas.services.transcript import TranscriptUnavailable

RECIPE = {'id': 'abcdefghijk', 'name': 'Bolo', 'video_title': 'Bolo fofinho', 'description': 'Inscreva-se!'}
EMPTY = {'ingredients': '', 'evidence': [], 'status': 'review', 'note': 'Sem lista.', 'issues': ['no_list']}
SETTINGS = dict(DEFAULTS)


class Speech(unittest.TestCase):
    def test_quantities(self):
        cases = {
            'duas xícaras': {2},
            'duas e meia xícaras': {2.5},
            'meia xícara': {0.5},
            'um quarto de xícara': {0.25},
            'duzentos e cinquenta gramas': {250},
            '1/2 xícara': {0.5},
            '½ xícara': {0.5},
            '1 e 1/2 xícara': {1.5},
            '2,5 kg': {2.5},
            'três ovos e duas gemas': {3, 2},
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(spoken.quantities(text), {round(float(x), 3) for x in expected})

    def test_clean_line_must_match_what_was_said(self):
        quote = 'aí você coloca duas xícaras de farinha de trigo, tá?'
        self.assertTrue(spoken.clean_line_ok('2 xícaras de farinha de trigo', quote))
        self.assertFalse(spoken.clean_line_ok('3 xícaras de farinha de trigo', quote))  # wrong amount
        self.assertFalse(spoken.clean_line_ok('2 xícaras de farinha de rosca', quote))  # word not said
        self.assertFalse(spoken.clean_line_ok('2 xícaras de farinha e 1 ovo', quote))
        self.assertTrue(spoken.clean_line_ok('250 g de manteiga', 'duzentos e cinquenta gramas de manteiga'))
        self.assertTrue(spoken.clean_line_ok('1/2 xícara de leite', 'meia xícara de leite'))
        self.assertTrue(spoken.clean_line_ok('2 ovos', 'dois ovos grandes'))
        self.assertFalse(spoken.clean_line_ok('', quote))

    def test_fillers_trimmed(self):
        self.assertEqual(
            spoken.trim_fillers('aí você coloca duas xícaras de farinha, tá?'), 'Duas xícaras de farinha'
        )
        self.assertEqual(
            spoken.trim_fillers('e agora vamos colocar uma pitada de sal né'), 'Uma pitada de sal'
        )

    def test_budget_keeps_ingredient_lines(self):
        chatter = {
            n: 'hoje o dia está lindo e eu quero conversar com vocês sobre a vida' for n in range(1, 400)
        }
        chatter[200] = 'agora coloca duas xícaras de farinha'
        trimmed, cut, fits = spoken.budget_sources({'fala': chatter}, limit=500)
        self.assertTrue(cut and fits)
        self.assertIn(200, trimmed['fala'])
        self.assertLess(len(trimmed['fala']), 10)
        small = {'fala': {1: 'dois ovos'}}
        self.assertEqual(spoken.budget_sources(small), (small, False, True))

    def test_validate_spoken(self):
        sources = {
            'fala': {1: 'aí coloca duas xícaras de farinha', 2: 'e uma pitada de sal'},
            'legenda': {1: 'dois ovos'},
        }
        raw = {
            'status': 'revisar',
            'items': [
                {
                    'fonte': 'fala',
                    'line': 1,
                    'quote': 'duas xícaras de farinha',
                    'texto': '2 xícaras de farinha',
                },
                {'fonte': 'fala', 'line': 2, 'quote': 'uma pitada de sal', 'texto': '3 pitadas de sal'},
                {'fonte': 'legenda', 'line': 1, 'quote': 'dois ovos', 'texto': '2 ovos'},
            ],
            'reason': 'ok',
        }
        out = spoken.validate_spoken(raw, sources)
        self.assertEqual(
            out['ingredients'].splitlines(), ['2 xícaras de farinha', 'Uma pitada de sal', '2 ovos']
        )
        self.assertEqual(out['status'], 'review')
        self.assertEqual(out['errors'], 0)
        bad = dict(raw, items=[{'fonte': 'fala', 'line': 1, 'quote': 'três xícaras', 'texto': 'x'}])
        self.assertEqual(spoken.validate_spoken(bad, sources)['errors'], 1)

    def test_reconcile_rejects_a_check_with_anything_not_said(self):
        sources = {'fala': {1: 'dois ovos', 2: 'uma xícara de leite'}}
        first = spoken.validate_spoken(
            {
                'status': 'revisar',
                'items': [{'fonte': 'fala', 'line': 1, 'quote': 'dois ovos', 'texto': '2 ovos'}],
                'reason': '',
            },
            sources,
        )
        invented = {
            'status': 'revisar',
            'items': [{'fonte': 'fala', 'line': 2, 'quote': 'manteiga', 'texto': 'x'}],
            'reason': '',
        }
        self.assertEqual(spoken.reconcile_spoken(first, invented, sources)['ingredients'], '2 ovos')
        better = {
            'status': 'revisar',
            'items': [
                {'fonte': 'fala', 'line': 1, 'quote': 'dois ovos', 'texto': '2 ovos'},
                {'fonte': 'fala', 'line': 2, 'quote': 'uma xícara de leite', 'texto': '1 xícara de leite'},
            ],
            'reason': '',
        }
        self.assertEqual(
            spoken.reconcile_spoken(first, better, sources)['ingredients'], '2 ovos\n1 xícara de leite'
        )


def spoken_reply(sources):
    items = []
    for name, lines in sources.items():
        for n, text in lines.items():
            if 'ovos' in text or 'farinha' in text:
                items.append({'fonte': name, 'line': n, 'quote': text, 'texto': text})
    return spoken.validate_spoken({'status': 'revisar', 'items': items, 'reason': ''}, sources)


class Pipeline(unittest.TestCase):
    def run_fallback(self, captions, audio, settings=None, duration='PT8M', audit=None):
        cap = (
            MagicMock(side_effect=captions)
            if isinstance(captions, Exception)
            else MagicMock(return_value=captions)
        )
        with (
            patch.object(listen, 'caption_lines', cap),
            patch(
                'receitas.services.groq.spoken_select', side_effect=lambda r, s, st, k: spoken_reply(s)
            ) as first,
            patch(
                'receitas.services.groq.spoken_audit', side_effect=audit or (lambda r, s, p, st, k: p)
            ) as second,
        ):
            result = listen.fallback(
                dict(RECIPE, duration=duration),
                dict(EMPTY),
                dict(SETTINGS, **(settings or {})),
                'k',
                audio=audio,
            )
        return result, first, second

    def test_both_sources(self):
        result, first, second = self.run_fallback({1: 'separe dois ovos'}, lambda r: {1: 'coloca farinha'})
        sources = first.call_args.args[1]
        self.assertEqual(set(sources), {'fala', 'legenda'})
        self.assertEqual(second.call_count, 1)
        self.assertEqual(result['source_kind'], 'transcript')
        self.assertEqual(result['status'], 'review')
        self.assertIn('— O que foi dito no vídeo —', result['transcript'])
        self.assertIn('no que foi dito no vídeo e na legenda', result['note'])
        lines = result['transcript'].splitlines()
        for e in result['evidence']:
            self.assertEqual(lines[e['line'] - 1], e['quote'])  # the panel highlights the right line

    def test_audio_fails_captions_used(self):
        def broken(r):
            raise AppError('audio_unavailable')

        result, first, _ = self.run_fallback({1: 'dois ovos'}, broken)
        self.assertEqual(set(first.call_args.args[1]), {'legenda'})
        self.assertIn('Usei só as legendas', result['note'])
        self.assertEqual(result['ingredients'], 'dois ovos')

    def test_no_captions_audio_only(self):
        result, first, _ = self.run_fallback(TranscriptUnavailable('sem legenda'), lambda r: {1: 'dois ovos'})
        self.assertEqual(set(first.call_args.args[1]), {'fala'})
        self.assertEqual(result['ingredients'], 'dois ovos')

    def test_nothing_works(self):
        def broken(r):
            raise AppError('audio_failed')

        result, first, _ = self.run_fallback(TranscriptUnavailable('sem legenda'), broken)
        first.assert_not_called()
        self.assertEqual(result['ingredients'], '')
        self.assertIn('sem legenda', result['note'])
        self.assertIn('transcript_unavailable', result['issues'])

    def test_blocked_pieces_are_reported_once_for_the_batch(self):
        def blocked(r):
            raise AppError('components_blocked')

        result, _, _ = self.run_fallback({1: 'dois ovos'}, blocked)
        self.assertEqual(result['listen_problems'], ['components_blocked'])

    def test_long_video_is_not_heard(self):
        heard = []
        result, _, _ = self.run_fallback({1: 'dois ovos'}, lambda r: heard.append(1) or {}, duration='PT2H5M')
        self.assertEqual(heard, [])
        self.assertIn('mais de 90 minutos', result['note'])

    def test_listening_off_and_captions_off(self):
        heard = []
        self.run_fallback(
            {1: 'dois ovos'}, lambda r: heard.append(1) or {}, settings={'listen_videos': False}
        )
        self.assertEqual(heard, [])
        result, first, _ = self.run_fallback({1: 'dois ovos'}, None, settings={'transcript_fallback': False})
        first.assert_not_called()
        self.assertEqual(result['ingredients'], '')

    def test_check_failure_keeps_the_first_list(self):
        def failing(*a):
            raise ServiceError('busy')

        result, _, _ = self.run_fallback(
            {1: 'dois ovos'}, None, settings={'listen_videos': False}, audit=failing
        )
        self.assertEqual(result['ingredients'], 'dois ovos')
        self.assertIn('segunda leitura', result['note'])

    def test_pause_goes_through(self):
        def paused(r):
            raise Cancelled()

        with self.assertRaises(Cancelled):
            self.run_fallback({1: 'dois ovos'}, paused)

    def test_segments_filter_silence_and_loops(self):
        reply = {
            'segments': [
                {'text': ' dois ovos ', 'no_speech_prob': 0.1, 'compression_ratio': 1.2},
                {'text': 'música', 'no_speech_prob': 0.9},
                {'text': 'obrigado obrigado obrigado', 'compression_ratio': 3.1},
                {'text': 'uma xícara de leite'},
            ]
        }
        self.assertEqual(listen.segment_lines(reply), {1: 'dois ovos', 2: 'uma xícara de leite'})
        self.assertEqual(listen.segment_lines({'text': 'só texto'}), {1: 'só texto'})

    def test_duration(self):
        self.assertEqual(listen.duration_minutes('PT8M30S'), 8.5)
        self.assertEqual(listen.duration_minutes('PT1H2M'), 62)
        self.assertIsNone(listen.duration_minutes(''))
        self.assertIsNone(listen.duration_minutes('P0D'))


class FakeProcess:
    def __init__(self, lines, code=0):
        self.stdout = iter(lines)
        self.code = code
        self.killed = False

    def wait(self):
        return self.code

    def poll(self):
        return self.code

    def kill(self):
        self.killed = True


class Audio(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = Path(t.name) / 'audio-temp'
        self.pieces = comp.Components(t.name, system='linux', arch='x64')

    def test_download_reports_progress_and_finds_the_file(self):
        target = self.folder / 'abcdefghijk.m4a'
        progress = []

        def run(command, **kwargs):
            self.assertIn('--js-runtimes', command)
            self.assertIn('wa[ext=m4a]/wa[ext=webm]/wa', command)
            self.assertEqual(kwargs['stdin'], listen.subprocess.DEVNULL)
            self.folder.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'audio')
            return FakeProcess(['[download]  10.0% of 2MiB', '[download] 100% of 2MiB', str(target)])

        path = listen.download_audio(
            'abcdefghijk', self.pieces, self.folder, progress=progress.append, run=run
        )
        self.assertEqual(path, target)
        self.assertEqual(progress, [10.0, 100.0])

    def test_download_errors_are_explained(self):
        cases = [
            (['ERROR: Private video'], 1, 'audio_unavailable'),
            (['File is larger than max-filesize'], 1, 'audio_too_long'),
            (['ERROR: something new'], 1, 'audio_failed'),
        ]
        for lines, code, kind in cases:
            with self.subTest(kind=kind), self.assertRaises(AppError) as caught:
                listen.download_audio(
                    'abcdefghijk',
                    self.pieces,
                    self.folder,
                    run=lambda c, lines=lines, code=code, **k: FakeProcess(lines, code),
                )
            self.assertEqual(caught.exception.kind, kind)

    def test_blocked_by_antivirus(self):
        def run(command, **kwargs):
            raise PermissionError

        with self.assertRaises(AppError) as caught:
            listen.download_audio('abcdefghijk', self.pieces, self.folder, run=run)
        self.assertEqual(caught.exception.kind, 'components_blocked')

    def test_pause_kills_the_download(self):
        stop = threading.Event()
        stop.set()
        process = FakeProcess(['[download] 1%'])
        with self.assertRaises(Cancelled):
            listen.download_audio(
                'abcdefghijk', self.pieces, self.folder, cancel=stop, run=lambda c, **k: process
            )
        self.assertTrue(process.killed)

    def test_transcribe_request(self):
        path = self.folder / 'a.m4a'
        self.folder.mkdir(parents=True)
        path.write_bytes(b'audio-bytes')
        with patch.object(listen, 'request', return_value={'segments': [{'text': 'dois ovos'}]}) as req:
            lines = listen.transcribe(path, 'chave', None)
        self.assertEqual(lines, {1: 'dois ovos'})
        kwargs = req.call_args.kwargs
        self.assertEqual(req.call_args.args[1], listen.WHISPER_URL)
        self.assertEqual(kwargs['data']['model'], 'whisper-large-v3')
        self.assertEqual(kwargs['data']['language'], 'pt')
        self.assertEqual(kwargs['data']['response_format'], 'verbose_json')
        self.assertEqual(kwargs['files']['file'][1], b'audio-bytes')  # bytes, so retries can resend

    def test_temp_folder_pruned(self):
        self.folder.mkdir(parents=True)
        (self.folder / 'old.m4a').write_bytes(b'x')
        listen.prune_temp(self.folder.parent)
        self.assertEqual(list(self.folder.iterdir()), [])


class Pieces(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)

    def test_asset_names(self):
        self.assertEqual(comp.ytdlp_asset('win32', 'x64'), 'yt-dlp.exe')
        self.assertEqual(comp.ytdlp_asset('darwin', 'arm64'), 'yt-dlp_macos')
        self.assertEqual(comp.ytdlp_asset('linux', 'arm64'), 'yt-dlp_linux_aarch64')
        self.assertEqual(comp.deno_asset('win32', 'x64'), 'deno-x86_64-pc-windows-msvc.zip')
        self.assertEqual(comp.deno_asset('darwin', 'arm64'), 'deno-aarch64-apple-darwin.zip')
        self.assertEqual(comp.deno_asset('linux', 'x64'), 'deno-x86_64-unknown-linux-gnu.zip')

    def fake_web(self, ytdlp=b'yt-dlp-program', deno=b'deno-program', bad_sum=False):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('deno', deno)
        zipped = archive.getvalue()
        sha = lambda data: hashlib.sha256(data).hexdigest()  # noqa: E731
        files = {
            'https://x/yt-dlp_linux': ytdlp,
            'https://x/SHA2-256SUMS': f'{"0" * 64 if bad_sum else sha(ytdlp)}  yt-dlp_linux\n'.encode(),
            'https://x/deno.zip': zipped,
            'https://x/deno.zip.sha256sum': f'{sha(zipped)}  deno-x86_64-unknown-linux-gnu.zip\n'.encode(),
        }
        releases = {
            comp.YTDLP_API: {
                'tag_name': '2026.11.23',
                'assets': [
                    {'name': 'yt-dlp_linux', 'browser_download_url': 'https://x/yt-dlp_linux'},
                    {'name': 'SHA2-256SUMS', 'browser_download_url': 'https://x/SHA2-256SUMS'},
                ],
            },
            comp.DENO_API: {
                'tag_name': 'v2.9.8',
                'assets': [
                    {
                        'name': 'deno-x86_64-unknown-linux-gnu.zip',
                        'browser_download_url': 'https://x/deno.zip',
                    },
                    {
                        'name': 'deno-x86_64-unknown-linux-gnu.zip.sha256sum',
                        'browser_download_url': 'https://x/deno.zip.sha256sum',
                    },
                ],
            },
        }

        class Response:
            def __init__(self, url):
                self.url, self.ok, self.status_code = url, True, 200
                self.content = files.get(url, b'')
                self.text = self.content.decode('utf-8', 'replace')
                self.headers = {'content-length': str(len(self.content))}

            def json(self):
                return releases[self.url]

            def iter_content(self, size):
                yield self.content

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return lambda url, **kwargs: Response(url)

    def test_install_verifies_and_makes_programs_runnable(self):
        pieces = comp.Components(self.home, system='linux', arch='x64', check=lambda p: True)
        with patch.object(comp.requests, 'get', side_effect=self.fake_web()):
            pieces.install()
        self.assertTrue(pieces.ready())
        self.assertEqual(pieces.ytdlp.read_bytes(), b'yt-dlp-program')
        self.assertEqual(pieces.deno.read_bytes(), b'deno-program')
        if os.name != 'nt':  # Windows has no "runnable" permission bit
            self.assertTrue(pieces.ytdlp.stat().st_mode & 0o100)
        self.assertEqual(pieces.state()['ytdlp'], '2026.11.23')
        self.assertIn('Peças prontas', pieces.summary())
        self.assertEqual(sorted(p.name for p in pieces.folder.iterdir()), ['deno', 'pecas.json', 'yt-dlp'])

    def test_wrong_checksum_is_refused(self):
        pieces = comp.Components(self.home, system='linux', arch='x64', check=lambda p: True)
        with patch.object(comp.requests, 'get', side_effect=self.fake_web(bad_sum=True)):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_damaged')
        self.assertFalse(pieces.ytdlp.exists())

    def test_offline_is_explained(self):
        pieces = comp.Components(self.home, system='linux', arch='x64', check=lambda p: True)
        with patch.object(comp.requests, 'get', side_effect=comp.requests.ConnectionError):
            with self.assertRaises(AppError) as caught:
                pieces.install()
        self.assertEqual(caught.exception.kind, 'components_offline')

    def test_quiet_update_only_when_due_and_never_breaks(self):
        pieces = comp.Components(self.home, system='linux', arch='x64', check=lambda p: True)
        with patch.object(comp.requests, 'get', side_effect=self.fake_web()):
            pieces.install()
        self.assertFalse(pieces.update())  # just checked
        pieces.save_state(checked='2000-01-01T00:00:00')
        with patch.object(comp.requests, 'get', side_effect=comp.requests.ConnectionError):
            self.assertFalse(pieces.update())
        self.assertTrue(pieces.ready())


class VideoLength(unittest.TestCase):
    def test_youtube_returns_duration(self):
        from receitas.services import youtube

        data = {
            'items': [
                {
                    'id': 'abcdefghijk',
                    'snippet': {'title': 't', 'channelTitle': 'c', 'description': 'd'},
                    'contentDetails': {'duration': 'PT9M'},
                }
            ]
        }
        with patch.object(youtube, 'request', return_value=data) as req:
            out = youtube.youtube(['abcdefghijk'], 'k')
        self.assertEqual(out['abcdefghijk']['duration'], 'PT9M')
        self.assertIn('contentDetails', req.call_args.kwargs['params']['part'])


if __name__ == '__main__':
    unittest.main()


class BenchmarkFindings(unittest.TestCase):
    """Fixes from the real 3.5 benchmark."""

    def test_invisible_characters_dont_break_quotes(self):
        from receitas.domain.extraction import source_lines, validate_selection

        description = '•⁠  ⁠2 caixinhas de leite condensado\n1 xícara  de  açúcar​'
        self.assertEqual(
            source_lines(description), {1: '• 2 caixinhas de leite condensado', 2: '1 xícara de açúcar'}
        )
        raw = {
            'status': 'encontrada',
            'items': [
                {'line': 1, 'quote': '• 2 caixinhas de leite condensado'},
                {'line': 2, 'quote': '1 xícara de açúcar'},
            ],
            'reason': '',
        }
        out = validate_selection(raw, description)
        self.assertEqual(
            out['ingredients'].splitlines(), ['2 caixinhas de leite condensado', '1 xícara de açúcar']
        )
        self.assertEqual(out['status'], 'grounded')

    def test_whisper_credit_lines_are_dropped(self):
        reply = {
            'segments': [
                {'text': 'Legendas por TIAGO ANDERSON'},
                {'text': 'dois ovos'},
                {'text': 'Obrigado por assistir!'},
            ]
        }
        self.assertEqual(listen.segment_lines(reply), {1: 'dois ovos'})
        self.assertEqual(listen.segment_lines({'text': 'Legendas pela comunidade Amara.org'}), {})

    def test_blocked_youtube_is_named_honestly(self):
        class RequestBlocked(Exception):
            pass

        fake = MagicMock()
        fake.return_value.list.side_effect = RequestBlocked('blocked')
        with patch.dict('sys.modules', {'youtube_transcript_api': MagicMock(YouTubeTranscriptApi=fake)}):
            from receitas.services.transcript import fetch_transcript

            with self.assertRaises(TranscriptUnavailable) as caught:
                fetch_transcript('abcdefghijk')
        self.assertTrue(caught.exception.blocked)
        self.assertIn('bloqueou', str(caught.exception))
        self.assertNotIn('não tem legendas', str(caught.exception))
        with self.assertRaises(AppError) as caught:
            listen.download_audio(
                'abcdefghijk',
                comp.Components(tempfile.mkdtemp(), system='linux', arch='x64'),
                Path(tempfile.mkdtemp()),
                run=lambda c, **k: FakeProcess(["ERROR: Sign in to confirm you're not a bot"], 1),
            )
        self.assertEqual(caught.exception.kind, 'youtube_blocked')

    def test_blocked_youtube_reported_once_for_the_batch(self):
        blocked = TranscriptUnavailable('bloqueou', blocked=True)

        def audio(r):
            raise AppError('youtube_blocked')

        with patch.object(listen, 'caption_lines', side_effect=blocked):
            result = listen.fallback(
                dict(RECIPE, duration='PT5M'), dict(EMPTY), dict(SETTINGS), 'k', audio=audio
            )
        self.assertEqual(result['listen_problems'], ['youtube_blocked'])
