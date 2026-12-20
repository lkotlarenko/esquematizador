"""3.20.1: what a full read of the code found, each kept from coming back."""

import gc
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from receitas.domain.names import uses_inline, wants_names
from receitas.errors import private_free
from receitas.services import components as comp
from receitas.services import listen, pace, transcript
from receitas.system import word

TEMPLATE = {'sections': [{'text': '{titulo}\n{intro}'}]}


class LateVisitsAfterAPause(unittest.TestCase):
    """A recipe already waiting for its turn when YouTube asks for a pause doesn't visit after it."""

    def test_a_waiting_caption_visit_is_skipped(self):
        lane = pace.Lane(gap_s=0.0)
        with patch.object(transcript, 'YOUTUBE', lane):
            api = MagicMock()
            first_inside = threading.Event()
            release = threading.Event()

            def listing(video_id):
                first_inside.set()
                release.wait(5)
                raise type('RequestBlocked', (Exception,), {})()

            api.return_value.list.side_effect = listing
            results = []

            def fetch(video_id):
                try:
                    transcript.fetch_transcript(video_id)
                except transcript.TranscriptUnavailable as exc:
                    results.append((video_id, exc.blocked, exc.detail))

            with patch('youtube_transcript_api.YouTubeTranscriptApi', api):
                one = threading.Thread(target=fetch, args=('abcdefghijk',))
                one.start()
                first_inside.wait(5)
                two = threading.Thread(target=fetch, args=('bcdefghijkl',))
                two.start()  # waits for its turn while the first one is refused
                time.sleep(0.3)
                release.set()
                one.join(5)
                two.join(5)
        self.assertEqual(api.return_value.list.call_count, 1)  # the second never visited
        second = dict((v, (b, d)) for v, b, d in results)['bcdefghijkl']
        self.assertTrue(second[0])
        self.assertIn('skipped', second[1])
        self.assertEqual(lane.blocked(), 'captions: RequestBlocked')  # the first reason is kept

    def test_a_waiting_audio_download_is_skipped(self):
        pieces = MagicMock(spec=['update', 'update_due'])
        pieces.update_due.return_value = False
        with tempfile.TemporaryDirectory() as d, patch.object(listen, 'download_audio') as download:
            real_turn = pace.YOUTUBE.turn

            def turn(cancel=None):
                pace.YOUTUBE.block('yt-dlp exit 1: bot')  # the pause came while this one waited
                return real_turn(cancel)

            with patch.object(pace.YOUTUBE, 'turn', side_effect=turn):
                with self.assertRaises(listen.AppError) as caught:
                    listen.download_with_repair('abcdefghijk', pieces, Path(d))
        download.assert_not_called()
        self.assertEqual(caught.exception.kind, 'youtube_blocked')
        self.assertEqual(pace.YOUTUBE.blocked(), 'yt-dlp exit 1: bot')


class CommentReasonKept(unittest.TestCase):
    def test_the_comment_steps_reason_reaches_copiar_detalhes(self):
        refused = transcript.TranscriptUnavailable(
            transcript.NO_CAPTIONS, detail='captions: TranscriptsDisabled'
        )
        with patch.object(listen, 'caption_lines', side_effect=refused):
            result = listen.fallback(
                {'id': 'abcdefghijk', 'name': 'Bolo', 'duration': 'PT1M'},
                {
                    'ingredients': '',
                    'note': '',
                    'issues': [],
                    'listen_detail': 'comments: youtube_key_invalid',
                },
                {'transcript_fallback': True, 'listen_videos': False},
                'k',
            )
        self.assertEqual(
            result['listen_detail'], 'comments: youtube_key_invalid; captions: TranscriptsDisabled'
        )


class Addresses(unittest.TestCase):
    def test_ip_addresses_are_left_out(self):
        self.assertEqual(private_free('connect to 142.250.79.46 port 443'), 'connect to <endereço> port 443')
        self.assertEqual(private_free('from 2a02:6ea0:c400::21 refused'), 'from <endereço> refused')
        # Times, versions and video ids are not addresses.
        for kept in ('às 12:30:45', 'yt-dlp 2026.12.12', 'Esquematizador 3.20.1', 'abcdefghijk: ERROR'):
            self.assertEqual(private_free(kept), kept)


class InlineThroughVariables(unittest.TestCase):
    """{ingredientes_linha} inside one of her variables still asks for the names without measures."""

    def test_directly_in_the_template(self):
        self.assertTrue(uses_inline({'sections': [{'text': 'Vai: {ingredientes_linha}'}]}))
        self.assertFalse(uses_inline(TEMPLATE))
        self.assertFalse(uses_inline(None))

    def test_inside_her_variables_however_deep(self):
        variables = [
            {'name': 'intro', 'options': ['Olá! {chamada}', 'Oi!']},
            {'name': 'chamada', 'options': ['Hoje tem {ingredientes_linha}.']},
        ]
        self.assertTrue(uses_inline(TEMPLATE, variables))
        self.assertFalse(uses_inline(TEMPLATE, variables[1:]))  # not used by this template

    def test_carried_by_the_template_and_loops_end(self):
        carried = dict(TEMPLATE, variaveis=[{'name': 'intro', 'options': ['{ingredientes_linha}']}])
        self.assertTrue(uses_inline(carried))
        looping = [{'name': 'intro', 'options': ['{outra}']}, {'name': 'outra', 'options': ['{intro}']}]
        self.assertFalse(uses_inline(TEMPLATE, looping))

    def test_the_switch_still_decides(self):
        variables = [{'name': 'intro', 'options': ['{ingredientes_linha}']}]
        on = {'template_data': TEMPLATE, 'inline_without_quantities': True}
        self.assertTrue(wants_names(on, variables))
        self.assertFalse(wants_names(dict(on, inline_without_quantities=False), variables))


class ClockSetAhead(unittest.TestCase):
    """A date saved while the computer's clock was wrong (ahead) never blocks yt-dlp updates."""

    def test_future_dates_count_as_due(self):
        now = datetime(2026, 12, 19, 12, 0)
        self.assertTrue(comp._due((now + timedelta(days=300)).isoformat(), now, comp.UPDATE_EVERY))
        self.assertFalse(comp._due((now - timedelta(hours=1)).isoformat(), now, comp.UPDATE_EVERY))
        self.assertTrue(comp._due('', now, comp.REFRESH_EVERY))
        self.assertTrue(comp._due(None, now, comp.REFRESH_EVERY))
        self.assertTrue(comp._due('quebrado', now, comp.REFRESH_EVERY))

    def test_refresh_after_a_future_date(self):
        with tempfile.TemporaryDirectory() as d:
            pieces = comp.Components(d, system='linux', arch='x64')
            pieces.save_state(refreshed=(datetime.now() + timedelta(days=30)).isoformat(timespec='seconds'))
            with patch.object(pieces, 'ready', return_value=False):  # stops right after the date check
                self.assertFalse(pieces.refresh())
            ahead = pieces.state()['refreshed']
            with (
                patch.object(pieces, 'ready', return_value=True),
                patch.object(pieces, '_release', return_value=('', '')) as release,
            ):
                pieces.refresh()
            release.assert_called_once()
            self.assertLess(pieces.state()['refreshed'], ahead)


class WordLetGoBeforeComCloses(unittest.TestCase):
    """Every Word object is released before COM closes for the thread (otherwise Windows may crash)."""

    def test_word_and_the_document_go_first(self):
        alive = []

        class Tracked:
            def __init__(self, name):
                self.name = name
                alive.append(name)

            def __del__(self):
                alive.remove(self.name)

        class FakeWord(Tracked):
            DisplayAlerts = 1

            def Quit(self, _):
                pass

        seen_at_finish = []

        def action(app, _started):
            document = Tracked('document')  # noqa: F841 - kept alive only by the error's traceback
            raise RuntimeError('Word disse não')

        def finish():
            gc.collect()
            seen_at_finish.append(list(alive))

        with self.assertRaises(RuntimeError):
            word.with_word(
                action,
                timeout=5,
                opener=lambda: FakeWord('word'),
                processes=lambda: set(),
                finish=finish,
                closer=lambda pids: [],
            )
        self.assertEqual(seen_at_finish, [[]])


class FrameBeforeUncloak(unittest.TestCase):
    def test_the_title_bar_is_themed_before_the_window_shows(self):
        from receitas.ui import present

        order = []
        window = MagicMock()
        window.winfo_exists.return_value = True
        state = present._Opening()
        state.mode = 'cloak'
        state.frame_theme = lambda w: order.append('frame')
        with (
            patch.dict(present._OPENING, {}, clear=False),
            patch.object(present.redraw, 'calm_resize'),
            patch.object(present.compositor, 'frame_handle', return_value=7),
            patch.object(present.compositor, 'uncloak', side_effect=lambda h: order.append('uncloak')),
        ):
            present._OPENING[window] = state
            present._reveal(window)
        self.assertEqual(order, ['frame', 'uncloak'])


if __name__ == '__main__':
    unittest.main()
