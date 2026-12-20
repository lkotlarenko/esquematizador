"""Listening to videos without a list: speech rules, the pipeline's failure matrix, audio, pieces."""

import hashlib
import io
import os
import tempfile
import threading
import time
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

    def test_budget_is_quick_for_a_long_video(self):
        # A 40-minute video can have thousands of spoken lines; trimming them took over 40 s
        # before 3.24 (the relevant lines were worked out again for every single line).
        chatter = {n: 'e aí gente, hoje vamos conversar bastante sobre a vida' for n in range(1, 3000)}
        chatter[1500] = 'agora coloca duas xícaras de farinha'
        started = time.perf_counter()
        trimmed, cut, fits = spoken.budget_sources({'fala': chatter}, limit=500)
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertTrue(cut and fits)
        self.assertIn(1500, trimmed['fala'])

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

    def test_captions_with_a_list_win_and_the_audio_is_never_heard(self):
        heard = []
        result, first, second = self.run_fallback(
            {1: 'separe dois ovos'}, lambda r: heard.append(1) or {1: 'coloca farinha'}
        )
        self.assertEqual(heard, [])  # stage 4 is never reached once stage 3 found the list
        self.assertEqual(set(first.call_args.args[1]), {'legenda'})
        self.assertEqual(second.call_count, 1)
        self.assertEqual(result['list_source'], 'captions')
        self.assertEqual(result['source_kind'], 'transcript')
        self.assertEqual(result['status'], 'review')
        self.assertIn('— Legenda do vídeo —', result['transcript'])
        self.assertIn('Lista tirada das legendas do vídeo', result['note'])
        lines = result['transcript'].splitlines()
        for e in result['evidence']:
            self.assertEqual(lines[e['line'] - 1], e['quote'])  # the panel highlights the right line

    def test_captions_without_a_list_then_the_audio(self):
        result, first, _ = self.run_fallback({1: 'oi gente, tudo bem?'}, lambda r: {1: 'coloca farinha'})
        self.assertEqual([set(c.args[1]) for c in first.call_args_list], [{'legenda'}, {'fala'}])
        self.assertEqual(result['list_source'], 'audio')
        self.assertEqual(result['ingredients'], 'coloca farinha')
        self.assertIn('— O que foi dito no vídeo —', result['transcript'])
        self.assertNotIn('Legenda', result['transcript'])
        self.assertIn('ouvi o vídeo', result['note'])

    def test_audio_fails_after_captions_without_a_list(self):
        def broken(r):
            raise AppError('audio_unavailable')

        result, first, _ = self.run_fallback({1: 'oi gente'}, broken)
        self.assertEqual(result['ingredients'], '')
        self.assertIn('— Legenda do vídeo —', result['transcript'])  # still shown, to write by hand
        self.assertEqual(result.get('list_source', ''), '')

    def test_no_captions_audio_only(self):
        result, first, _ = self.run_fallback(TranscriptUnavailable('sem legenda'), lambda r: {1: 'dois ovos'})
        self.assertEqual(set(first.call_args.args[1]), {'fala'})
        self.assertEqual(result['ingredients'], 'dois ovos')
        self.assertEqual(result['list_source'], 'audio')

    def test_a_failed_reading_of_the_captions_still_tries_the_audio(self):
        calls = []

        def select(r, sources, st, k):
            calls.append(set(sources))
            if 'legenda' in sources:
                raise ServiceError('busy')
            return spoken_reply(sources)

        with (
            patch.object(listen, 'caption_lines', MagicMock(return_value={1: 'dois ovos'})),
            patch('receitas.services.groq.spoken_select', side_effect=select),
            patch('receitas.services.groq.spoken_audit', side_effect=lambda r, s, p, st, k: p),
        ):
            result = listen.fallback(
                dict(RECIPE, duration='PT8M'),
                dict(EMPTY),
                dict(SETTINGS),
                'k',
                audio=lambda r: {1: 'dois ovos'},
            )
        self.assertEqual(calls, [{'legenda'}, {'fala'}])
        self.assertEqual(result['list_source'], 'audio')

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

        result, _, _ = self.run_fallback({1: 'oi gente'}, blocked)  # captions without a list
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
            self.run_fallback({1: 'oi gente'}, paused)  # reaches the audio: captions had no list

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
        self.assertEqual(comp.ytdlp_asset('win32', 'x64'), 'yt-dlp_win.zip')  # the folder version
        self.assertEqual(comp.ytdlp_asset('win32', 'arm64'), 'yt-dlp_win_arm64.zip')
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


class NoBackgroundDownloads(unittest.TestCase):
    """The pieces are refreshed only while a search she started needs them, never by themselves."""

    def test_startup_downloads_nothing(self):
        import inspect

        from receitas.ui.listening import ListeningMixin

        source = inspect.getsource(ListeningMixin.listening_startup)
        self.assertNotIn('.update', source)
        self.assertNotIn('Thread(', source)

    def test_refresh_happens_inside_the_search(self):
        calls = []

        class Pieces:
            def update_due(self):
                return True

            def update(self):
                calls.append('update')

        steps = []
        with patch.object(
            listen, 'download_audio', side_effect=lambda *a, **k: calls.append('download') or Path('a.m4a')
        ):
            listen.download_with_repair('abcdefghijk', Pieces(), Path('.'), step=steps.append)
        self.assertEqual(calls, ['update', 'download'])
        self.assertTrue(steps and 'peças' in steps[0])


if __name__ == '__main__':
    unittest.main()
