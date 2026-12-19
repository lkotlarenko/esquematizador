"""3.20: when the description has no list — the channel's own comment, a polite queue for YouTube's
pages, a real "pause" told apart from one video's problem, and nothing private in "Copiar detalhes".
"""

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from receitas.domain.review import ATTENTION, BLOCKED_CARD, LOOK, card_state
from receitas.errors import AppError, describe, private_free, support_report
from receitas.services import components as comp
from receitas.services import listen, pace, pipeline, transcript, youtube
from receitas.services.http import Cancelled, ServiceError
from receitas.system import compositor

# Real yt-dlp messages (the robot check uses a curly apostrophe).
BOT = 'ERROR: [youtube] abcdefghijk: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies for the authentication.'
AGE = 'ERROR: [youtube] abcdefghijk: Sign in to confirm your age. This video may be inappropriate for some users.'
TOO_MANY = 'ERROR: [youtube] abcdefghijk: Unable to download API page: HTTP Error 429: Too Many Requests'
FORBIDDEN = 'ERROR: unable to download video data: HTTP Error 403: Forbidden'
PRIVATE = "ERROR: [youtube] abcdefghijk: Private video. Sign in if you've been granted access to this video."
OUTDATED = (
    'ERROR: [youtube] abcdefghijk: Unable to extract nsig function code; please report this issue on GitHub'
)
LINK = 'ERROR: unable to download video data: https://rr2---sn-x.googlevideo.com/videoplayback?ip=2a02:6ea0::21 HTTP Error 403: Forbidden'


class FakeProcess:
    def __init__(self, lines, code=0):
        self.stdout = iter(lines)
        self.code = code

    def wait(self):
        return self.code

    def poll(self):
        return self.code

    def kill(self):
        pass


class Classification(unittest.TestCase):
    """Only a robot check or "too many requests" is a pause for the whole connection."""

    def kind(self, *lines, code=1):
        return listen.ytdlp_problem(list(lines), code).kind

    def test_real_blocks(self):
        self.assertEqual(self.kind(BOT), 'youtube_blocked')
        self.assertEqual(self.kind("ERROR: Sign in to confirm you're not a bot"), 'youtube_blocked')
        self.assertEqual(self.kind(TOO_MANY), 'youtube_blocked')

    def test_one_video_problems_are_not_blocks(self):
        # Before 3.20, "confirm your age" matched "confirm you" and was taken for a block.
        age = listen.ytdlp_problem([AGE], 1)
        self.assertEqual(age.kind, 'audio_unavailable')
        self.assertIn('restrição de idade', str(age))
        self.assertEqual(self.kind(PRIVATE), 'audio_unavailable')
        self.assertEqual(self.kind(FORBIDDEN), 'audio_refused')
        self.assertEqual(
            self.kind('File is larger than max-filesize (30 MiB > 24 MiB). Aborting.'), 'audio_too_long'
        )
        outdated = listen.ytdlp_problem([OUTDATED], 1)
        self.assertEqual(outdated.kind, 'audio_failed')
        self.assertIn('[outdated?]', outdated.detail)
        self.assertEqual(self.kind('ERROR: something new'), 'audio_failed')

    def test_only_error_lines_count(self):
        # A warning about another way yt-dlp tried first is not why it failed.
        warning = 'WARNING: [youtube] tv client: Sign in to confirm you’re not a bot'
        self.assertEqual(self.kind(warning, FORBIDDEN), 'audio_refused')

    def test_success_is_success_whatever_the_warnings(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'audio'
            target = folder / 'abcdefghijk.m4a'
            pieces = comp.Components(d, system='linux', arch='x64')

            def run(command, **kwargs):
                self.assertIn('youtube:skip=hls', command)  # no streaming playlists: one visit less
                self.assertIn('--sleep-requests', command)
                folder.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'audio')
                return FakeProcess(['WARNING: [youtube] Sign in to confirm you’re not a bot', str(target)])

            self.assertEqual(listen.download_audio('abcdefghijk', pieces, folder, run=run), target)

    def test_detail_keeps_the_reason_without_links(self):
        problem = listen.ytdlp_problem([LINK], 1)
        self.assertIn('HTTP Error 403', problem.detail)
        self.assertNotIn('googlevideo', problem.detail)
        self.assertNotIn('2a02', problem.detail)

    def test_captions_library_errors(self):
        def named(name, base=Exception):
            return type(name, (base,), {})()

        for name in ('RequestBlocked', 'IpBlocked'):
            problem = transcript.explain(named(name))
            self.assertTrue(problem.blocked, name)
            self.assertEqual(problem.detail, f'captions: {name}')
        for name, words in (
            ('AgeRestricted', 'restrição de idade'),
            ('TranscriptsDisabled', 'não tem legendas'),
            ('NoTranscriptFound', 'não tem legendas'),
            ('VideoUnavailable', 'não está disponível'),
            ('YouTubeRequestFailed', 'não entregou'),
        ):
            problem = transcript.explain(named(name))
            self.assertFalse(problem.blocked, name)
            self.assertIn(words, str(problem))
        offline = transcript.explain(transcript.requests.ConnectionError())
        self.assertFalse(offline.blocked)
        self.assertIn('internet', str(offline))


class Queue(unittest.TestCase):
    """Captions and audio never visit YouTube's pages at the same time, and pause between visits."""

    def test_visits_one_at_a_time_with_a_gap(self):
        lane = pace.Lane(gap_s=0.15)
        visits = []

        def visit():
            with lane.turn():
                start = time.monotonic()
                time.sleep(0.05)
                visits.append((start, time.monotonic()))

        threads = [threading.Thread(target=visit) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        visits.sort()
        self.assertEqual(len(visits), 4)
        for (_, end), (start, _) in zip(visits, visits[1:], strict=False):
            self.assertGreaterEqual(start - end, 0.14)  # never overlapping, and a pause between

    def test_pause_while_waiting(self):
        lane = pace.Lane(gap_s=5)
        with lane.turn():
            pass
        stop = threading.Event()
        stop.set()
        with self.assertRaises(Cancelled), lane.turn(stop):
            pass

    def test_block_lasts_for_the_search(self):
        lane = pace.Lane()
        self.assertEqual(lane.blocked(), '')
        lane.block('captions: RequestBlocked')
        self.assertEqual(lane.blocked(), 'captions: RequestBlocked')
        lane.reset()
        self.assertEqual(lane.blocked(), '')

    def test_captions_wait_their_turn_and_stop_after_a_block(self):
        api = MagicMock()
        api.return_value.list.side_effect = type('RequestBlocked', (Exception,), {})()
        with patch('youtube_transcript_api.YouTubeTranscriptApi', api):
            with self.assertRaises(transcript.TranscriptUnavailable) as caught:
                transcript.fetch_transcript('abcdefghijk')
            self.assertTrue(caught.exception.blocked)
            self.assertTrue(pace.YOUTUBE.blocked())
            # The next recipe of the same search doesn't insist.
            with self.assertRaises(transcript.TranscriptUnavailable) as again:
                transcript.fetch_transcript('bcdefghijkl')
        self.assertTrue(again.exception.blocked)
        self.assertEqual(api.return_value.list.call_count, 1)


class Retries(unittest.TestCase):
    """At most one more try, and only for what a try can fix."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.pieces = MagicMock(spec=['update', 'update_due', 'heal', 'refresh', 'ready'])
        self.pieces.update_due.return_value = False

    def run_with(self, *outcomes):
        calls = []

        def download(*args, **kwargs):
            calls.append(1)
            outcome = outcomes[len(calls) - 1]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        slept = []
        with patch.object(listen, 'download_audio', download):
            try:
                result = listen.download_with_repair('abc', self.pieces, self.home, sleep=slept.append)
            except AppError as exc:
                result = exc
        return result, len(calls), slept

    def test_forbidden_once_is_tried_again_after_a_pause(self):
        result, calls, slept = self.run_with(AppError('audio_refused', detail='403'), Path('a.m4a'))
        self.assertEqual((result, calls, slept), (Path('a.m4a'), 2, [listen.REFUSED_WAIT_S]))
        self.pieces.heal.assert_not_called()

    def test_forbidden_twice_is_explained(self):
        result, calls, _ = self.run_with(AppError('audio_refused'), AppError('audio_refused'))
        self.assertEqual((result.kind, calls), ('audio_failed', 2))

    def test_a_block_is_never_insisted_on(self):
        result, calls, slept = self.run_with(AppError('youtube_blocked', detail='bot'))
        self.assertEqual((result.kind, calls, slept), ('youtube_blocked', 1, []))
        self.assertTrue(pace.YOUTUBE.blocked())
        # The next recipe of the search doesn't even start yt-dlp.
        result, calls, _ = self.run_with(Path('never.m4a'))
        self.assertEqual((result.kind, calls), ('youtube_blocked', 0))

    def test_outdated_looks_for_a_newer_ytdlp_first(self):
        self.pieces.refresh.return_value = True
        result, calls, _ = self.run_with(AppError('audio_failed', detail='x [outdated?]'), Path('a.m4a'))
        self.assertEqual((result, calls), (Path('a.m4a'), 2))
        self.pieces.refresh.assert_called_once()

    def test_refresh_is_rare(self):
        with tempfile.TemporaryDirectory() as d:
            pieces = comp.Components(d, system='linux', arch='x64')
            pieces.save_state(refreshed=comp.datetime.now().isoformat(timespec='seconds'))
            with patch.object(pieces, '_release') as release:
                self.assertFalse(pieces.refresh())
            release.assert_not_called()


class Fallback(unittest.TestCase):
    """The big window only when YouTube's pause is why a recipe has no list."""

    def run_fallback(self, captions, audio, reply=None):
        cap = (
            MagicMock(side_effect=captions)
            if isinstance(captions, Exception)
            else MagicMock(return_value=captions)
        )
        chosen = reply or (
            lambda r, s, st, k: {
                'ingredients': '',
                'evidence': [],
                'status': 'review',
                'note': '',
                'issues': [],
            }
        )
        with (
            patch.object(listen, 'caption_lines', cap),
            patch('receitas.services.groq.spoken_select', side_effect=chosen),
            patch('receitas.services.groq.spoken_audit', side_effect=lambda r, s, p, st, k: p),
        ):
            return listen.fallback(
                {'id': 'abcdefghijk', 'name': 'Bolo', 'video_title': 'Bolo', 'duration': 'PT1M'},
                {'ingredients': '', 'status': 'review', 'note': '', 'issues': [], 'evidence': []},
                {'transcript_fallback': True, 'listen_videos': True, 'cleanup_pass': False},
                'k',
                audio=audio,
            )

    @staticmethod
    def blocked_audio(recipe):
        raise AppError('youtube_blocked', detail='yt-dlp exit 1: bot')

    def test_list_from_captions_means_no_alarm(self):
        def found(r, sources, st, k):
            return {
                'ingredients': 'dois ovos',
                'evidence': [{'source': 'legenda', 'line': 1, 'quote': 'dois ovos'}],
                'status': 'review',
                'note': '',
                'issues': [],
            }

        result = self.run_fallback({1: 'dois ovos'}, self.blocked_audio, found)
        self.assertEqual(result['ingredients'], 'dois ovos')
        self.assertNotIn('youtube_blocked', result['listen_problems'])
        self.assertNotIn('youtube_blocked', result['issues'])

    def test_no_list_because_of_the_pause(self):
        blocked = transcript.TranscriptUnavailable(
            transcript.BLOCKED, blocked=True, detail='captions: IpBlocked'
        )
        result = self.run_fallback(blocked, self.blocked_audio)
        self.assertEqual(result['listen_problems'], ['youtube_blocked'])
        self.assertIn('youtube_blocked', result['issues'])
        self.assertIn('captions: IpBlocked', result['listen_detail'])
        self.assertIn('yt-dlp exit 1: bot', result['listen_detail'])
        self.assertEqual(card_state(dict(result, channel='Canal', name='Bolo')).explanation, BLOCKED_CARD)

    def test_no_captions_is_not_a_pause(self):
        result = self.run_fallback(transcript.TranscriptUnavailable(transcript.NO_CAPTIONS), lambda r: {})
        self.assertEqual(result['listen_problems'], [])
        self.assertNotIn('youtube_blocked', result['issues'])


COMMENTS = {
    'items': [
        {
            'snippet': {
                'topLevelComment': {
                    'snippet': {'authorChannelId': {'value': 'UCfa'}, 'textOriginal': 'Que delícia!'}
                }
            }
        },
        {
            'snippet': {
                'topLevelComment': {
                    'snippet': {'authorChannelId': {'value': 'UCdono'}, 'textOriginal': 'Obrigada ♥'}
                }
            }
        },
        {
            'snippet': {
                'topLevelComment': {
                    'snippet': {
                        'authorChannelId': {'value': 'UCdono'},
                        'textOriginal': 'Ingredientes:\n3 ovos\n1 lata de leite condensado',
                    }
                }
            }
        },
        {'snippet': {'topLevelComment': {'snippet': {'textOriginal': 'sem autor'}}}},
    ]
}


class ChannelComment(unittest.TestCase):
    """The official API (1 unit of quota), only the channel's own comments, never an error."""

    def test_only_the_channels_own_comments(self):
        with patch.object(youtube, 'request', return_value=COMMENTS) as request:
            text = youtube.author_comments('abcdefghijk', 'UCdono', 'key')
        self.assertEqual(text, 'Ingredientes:\n3 ovos\n1 lata de leite condensado\n\nObrigada ♥')
        self.assertNotIn('delícia', text)
        params = request.call_args.kwargs['params']
        self.assertEqual(
            (params['videoId'], params['part'], params['order']), ('abcdefghijk', 'snippet', 'relevance')
        )
        self.assertIn('googleapis.com/youtube/v3/commentThreads', request.call_args.args[1])

    def test_comments_turned_off_or_any_problem_is_silent(self):
        detail = []
        refused = ServiceError('youtube_key_invalid', detail='status 403 youtube commentsDisabled')
        with patch.object(youtube, 'request', side_effect=refused):
            self.assertEqual(youtube.author_comments('abcdefghijk', 'UCdono', 'key', detail=detail), '')
        self.assertIn('commentsDisabled', detail[0])
        with patch.object(youtube, 'request') as request:
            self.assertEqual(youtube.author_comments('abcdefghijk', '', 'key'), '')
        request.assert_not_called()
        with patch.object(youtube, 'request', side_effect=Cancelled()), self.assertRaises(Cancelled):
            youtube.author_comments('abcdefghijk', 'UCdono', 'key')

    def read(self, comment, settings=None):
        def extract(recipe, s, k):
            if '3 ovos' in recipe['description']:
                line = recipe['description'].splitlines().index('3 ovos') + 1
                return {
                    'ingredients': '3 ovos',
                    'evidence': [{'line': line, 'quote': '3 ovos'}],
                    'status': 'grounded',
                    'note': '',
                    'issues': [],
                }
            return {
                'ingredients': '',
                'evidence': [],
                'status': 'review',
                'note': 'Sem lista.',
                'issues': ['no_list'],
            }

        listened = []
        row = {'id': 'abcdefghijk', 'name': '', 'ingredients': '', 'file': '', 'status': 'pending'}
        snippet = {
            'channelId': 'UCdono',
            'channelTitle': 'Canal',
            'title': 'Bolo',
            'description': 'Link na bio!',
        }
        ctx = pipeline.ReadContext(
            settings=dict(
                {
                    'auto_generate': False,
                    'double_check': False,
                    'transcript_fallback': True,
                    'listen_videos': False,
                },
                **(settings or {}),
            ),
            groq_key='g',
            youtube_key='y',
            home=Path(tempfile.gettempdir()),
        )
        with (
            patch.object(pipeline, 'extract', side_effect=extract),
            patch.object(pipeline, 'author_comments', return_value=comment) as comments,
            patch.object(
                pipeline.listen,
                'fallback',
                side_effect=lambda r, result, *a, **k: listened.append(1) or result,
            ),
            patch.object(pipeline, 'finish_list', side_effect=lambda result, s, source: result),
        ):
            pipeline.read_recipe(row, snippet, ctx)
        return row, comments, listened

    def test_list_from_the_channels_comment(self):
        row, comments, _ = self.read('Ingredientes:\n3 ovos')
        comments.assert_called_once()
        self.assertEqual(comments.call_args.args[:3], ('abcdefghijk', 'UCdono', 'y'))
        self.assertEqual(row['ingredients'], '3 ovos')
        self.assertIn(pipeline.COMMENT_HEADING, row['description'])
        self.assertTrue(row['description'].startswith('Link na bio!'))  # the description stays first
        self.assertIn('author_comment', row['issues'])
        self.assertEqual(card_state(row).kind, LOOK)

    def test_no_comment_goes_on_to_captions_and_audio(self):
        row, _, listened = self.read('')
        self.assertEqual(listened, [1])
        self.assertEqual(row['description'], 'Link na bio!')

    def test_the_switch_turns_it_off(self):
        _, comments, _ = self.read('3 ovos', settings={'author_comment': False})
        comments.assert_not_called()


class CopyDetails(unittest.TestCase):
    def test_nothing_private_goes_to_the_clipboard(self):
        folder = 'C:' + '\\' + 'Users' + '\\' + 'Ana Maria' + '\\AppData'
        text = support_report(
            'youtube_blocked',
            f'yt-dlp: {LINK} at {folder} for ana@exemplo.com with ' + 'gsk_' + 'abcdefghij1234567890',
            '3.20.0',
            'Windows 11',
            'Peça de ouvir: 2026.12.12',
        )
        self.assertIn('Esquematizador 3.20.0 · Windows 11', text)
        self.assertIn('Problema: youtube_blocked', text)
        self.assertIn('HTTP Error 403', text)
        for private in ('googlevideo', '2a02', 'Ana Maria', 'Maria', 'exemplo.com', 'gsk_', 'https'):
            self.assertNotIn(private, text)
        self.assertEqual(private_free('/home' + '/exemplo/x.log'), '<pasta>/x.log')

    def test_dialog_text_mentions_waiting_router_and_vpn(self):
        friendly = describe('youtube_blocked')
        steps = ' '.join(friendly.steps)
        for words in ('30 minutos', 'VPN', 'roteador', 'escreva os ingredientes'):
            self.assertIn(words, steps)
        self.assertEqual(
            card_state({'ingredients': '', 'issues': ['youtube_blocked'], 'status': 'review'}).kind, ATTENTION
        )


class DarkTitleBar(unittest.TestCase):
    def test_attribute_and_the_older_number(self):
        api = MagicMock()
        api.DwmSetWindowAttribute.return_value = 0
        self.assertTrue(compositor.dark_frame(1234, True, api))
        self.assertEqual(api.DwmSetWindowAttribute.call_args.args[1], compositor.DARK_MODE)
        api.DwmSetWindowAttribute.side_effect = [1, 0]  # Windows 10 before 20H1 knows only 19
        self.assertTrue(compositor.dark_frame(1234, True, api))
        self.assertEqual(api.DwmSetWindowAttribute.call_args.args[1], compositor.DARK_MODE_BEFORE_20H1)
        api.DwmSetWindowAttribute.side_effect = [1, 1]
        self.assertFalse(compositor.dark_frame(1234, True, api))
        self.assertFalse(compositor.dark_frame(0, True, api))  # no frame yet

    def test_repaint_asks_for_the_frame_only(self):
        user32 = MagicMock()
        user32.SetWindowPos.return_value = 1
        self.assertTrue(compositor.repaint_frame(99, user32))
        self.assertEqual(user32.SetWindowPos.call_args.args[-1], compositor.FRAME_FLAGS)


if __name__ == '__main__':
    unittest.main()
