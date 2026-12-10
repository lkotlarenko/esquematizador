"""Requests to the AI wait their turn in each model's per-minute allowance (3.18.1).

Before 3.18.1 three recipes read at once used Groq's free allowance (8,000 tokens a minute per
model) up in seconds; every reader was then told "O serviço pediu uma pausa", again and again.
These checks cover the pacing that replaced that: the allowance is learned from Groq's replies,
each model has its own, turns are first come first served, the waiting is called a turn (not a
pause), Groq's wait headers are read correctly, and a batch finishes close to the fastest the
allowance permits without a single "slow down".
"""

import json
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from requests.structures import CaseInsensitiveDict

from receitas.services import http

GROQ = 'https://api.groq.com/openai/v1/chat/completions'


def reset() -> None:
    with http._gate_lock:
        http._allowance.clear()
        http._first.clear()
        http._queues.clear()
        http._model_until.clear()
        http._daily_until.clear()
        http._groq_until = 0.0
        http._key_seen = None


def reply(status=200, used=500, limit=8000, left=7000, retry=None):
    headers = {'x-ratelimit-limit-tokens': str(limit), 'x-ratelimit-remaining-tokens': str(left)}
    if retry is not None:
        headers['retry-after'] = str(retry)
    headers = CaseInsensitiveDict(headers)  # like a real reply
    body = {'choices': [], 'usage': {'total_tokens': used}} if status == 200 else {'error': {}}
    return SimpleNamespace(ok=status == 200, status_code=status, headers=headers, json=lambda: body)


def chat(model='openai/gpt-oss-20b', chars=6000):
    return {
        'model': model,
        'messages': [{'role': 'user', 'content': 'x' * chars}],
        'max_completion_tokens': 8192,
    }


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, n):
        self.sleeps.append(n)
        self.now += n


class Clocked(unittest.TestCase):
    def setUp(self):
        reset()
        self.addCleanup(reset)
        self.clock = FakeClock()
        for name, fake in (('monotonic', self.clock.monotonic), ('sleep', self.clock.sleep)):
            p = patch.object(http.time, name, side_effect=fake)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(http.random, 'uniform', return_value=0.0)
        p.start()
        self.addCleanup(p.stop)


class WaitHeaders(unittest.TestCase):
    def test_groq_durations(self):
        cases = {
            '540ms': 0.54,
            '2.812s': 2.812,
            '1m12s': 72.0,
            '1m26.4s': 86.4,
            '1h2m3.5s': 3723.5,
            '7': 7.0,
            '0.5': 0.5,
            '': None,
            None: None,
            'soon': None,
            'nan': None,
        }
        for text, seconds in cases.items():
            with self.subTest(text=text):
                self.assertEqual(http._duration(text), seconds)

    def test_retry_after_in_any_of_the_forms(self):
        self.assertEqual(http._retry_seconds('12', 5), 12)
        self.assertEqual(http._retry_seconds('540ms', 5), 0.54)
        self.assertEqual(http._retry_seconds('1m12s', 5), 72)
        self.assertEqual(http._retry_seconds('nonsense', 5), 5)

    def test_without_retry_after_the_token_reset_header_is_used(self):
        clock = FakeClock()
        limited = SimpleNamespace(
            ok=False, status_code=429, headers={'x-ratelimit-reset-tokens': '7.5s'}, json=lambda: {}
        )
        with (
            patch.object(http.time, 'monotonic', side_effect=clock.monotonic),
            patch.object(http.time, 'sleep', side_effect=clock.sleep),
            patch.object(http.random, 'uniform', return_value=0.0),
            patch.object(http.requests, 'request', side_effect=[limited, reply()]),
        ):
            reset()
            http.request('POST', GROQ, json={'model': 'm'})
            reset()
        self.assertAlmostEqual(sum(clock.sleeps), 7.5)


class Isolation(Clocked):
    def test_a_pause_for_one_model_never_holds_up_another_or_youtube(self):
        with patch.object(http.requests, 'request', side_effect=[reply(429, retry=40), reply(), reply()]):
            with self.assertRaises(http.ServiceError):
                with http.waiting_notice(lambda s: None, http.Patience(10)):
                    http.request('POST', GROQ, json=chat('big'))
            http.request('POST', GROQ, json=chat('small'))
            http.request('GET', 'https://www.googleapis.com/youtube/v3/videos')
        self.assertEqual(self.clock.sleeps, [])

    def test_whisper_has_its_own_cooldown(self):
        url = 'https://api.groq.com/openai/v1/audio/transcriptions'
        with patch.object(http.requests, 'request', side_effect=[reply(429, retry=5), reply()]):
            http.request('POST', url, data={'model': 'whisper-large-v3'}, files={})
        self.assertIn('whisper-large-v3', http._model_until)
        self.assertEqual(http._groq_until, 0.0)
        with patch.object(http.requests, 'request', side_effect=[reply()]):
            started = self.clock.now
            http.request('POST', GROQ, json=chat('openai/gpt-oss-20b'))
        self.assertEqual(self.clock.now, started)  # the chat model did not wait for Whisper


class Turns(Clocked):
    def test_the_allowance_is_learned_and_a_request_waits_for_room(self):
        need = http.estimate_tokens(chat())
        with patch.object(http.requests, 'request', side_effect=[reply(left=0), reply()]):
            http.request('POST', GROQ, json=chat())  # first: tells us 0 left
            http.request('POST', GROQ, json=chat())  # waits until the minute has refilled enough
        self.assertAlmostEqual(sum(self.clock.sleeps), need * 60 / 8000, delta=0.25)

    def test_what_was_set_aside_and_not_used_comes_back(self):
        with patch.object(http.requests, 'request', side_effect=[reply(left=8000)]):
            http.request('POST', GROQ, json=chat())
        allowance = http._allowance['openai/gpt-oss-20b']
        reserved = http._take_turn('openai/gpt-oss-20b', 3000)
        self.assertAlmostEqual(allowance.left, 5000)
        http._note_allowance('openai/gpt-oss-20b', {}, reserved, used=1200)
        self.assertAlmostEqual(allowance.left, 6800)
        self.assertEqual(allowance.pending, 0)

    def test_groq_number_counts_minus_requests_still_on_their_way(self):
        with patch.object(http.requests, 'request', side_effect=[reply(left=8000)]):
            http.request('POST', GROQ, json=chat())
        a = http._take_turn('openai/gpt-oss-20b', 2000)
        b = http._take_turn('openai/gpt-oss-20b', 2500)
        http._note_allowance('openai/gpt-oss-20b', reply(left=6000).headers, a, used=1800)
        self.assertAlmostEqual(http._allowance['openai/gpt-oss-20b'].left, 6000 - b)

    def test_queued_wait_is_a_turn_not_a_pause(self):
        paused, turns = [], []
        with patch.object(http.requests, 'request', side_effect=[reply(left=0), reply()]):
            with http.waiting_notice(paused.append, turn=turns.append):
                http.request('POST', GROQ, json=chat())
                http.request('POST', GROQ, json=chat())
        self.assertEqual(paused, [])
        self.assertGreater(turns[0], http.QUIET_TURN)
        self.assertEqual(turns[-1], 0)  # the card goes back to "Lendo…"

    def test_a_short_slow_down_is_a_turn_and_a_long_one_a_pause(self):
        for retry, kind in ((5, 'turn'), (30, 'pause')):
            reset()
            paused, turns = [], []
            with (
                self.subTest(retry=retry),
                patch.object(http.requests, 'request', side_effect=[reply(429, retry=retry), reply()]),
                http.waiting_notice(paused.append, turn=turns.append),
            ):
                http.request('POST', GROQ, json=chat())
                self.assertEqual(bool(paused), kind == 'pause')
                self.assertEqual(any(turns), kind == 'turn')


class RealThreads(unittest.TestCase):
    """Real clock, tiny waits: who goes first."""

    def setUp(self):
        reset()
        self.addCleanup(reset)

    def test_the_first_request_goes_alone_until_its_reply(self):
        self.assertEqual(http._take_turn('m', 1000), 0.0)
        went = threading.Event()
        threading.Thread(target=lambda: (http._take_turn('m', 1000), went.set()), daemon=True).start()
        self.assertFalse(went.wait(0.5), 'a second request must wait for the first reply')
        http._note_allowance('m', reply(left=8000).headers, 0.0)
        self.assertTrue(went.wait(2))

    def test_first_come_first_served_whatever_the_size(self):
        http._note_allowance('m', reply(left=8000).headers, 0.0)  # learn the allowance
        with http._gate_lock:
            http._allowance['m'].left = 0.0
            http._allowance['m'].limit = 6000.0  # 100 tokens a second
        order = []

        def ask(name, need):
            http._take_turn('m', need)
            order.append(name)

        big = threading.Thread(target=ask, args=('big', 60))
        big.start()
        time.sleep(0.1)
        small = threading.Thread(target=ask, args=('small', 5))  # would fit sooner, but came later
        small.start()
        big.join(5)
        small.join(5)
        self.assertEqual(order, ['big', 'small'])

    def test_pausar_stops_a_wait_for_a_turn_at_once(self):
        http._note_allowance('m', reply(left=0, limit=60).headers, 0.0)  # one token a second
        cancel = threading.Event()
        threading.Timer(0.2, cancel.set).start()
        started = time.monotonic()
        with self.assertRaises(http.Cancelled):
            http._take_turn('m', 50, cancel)
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(list(http._queues['m']), [], 'a stopped request leaves the queue')


def daily(retry=600):
    message = (
        'Rate limit reached for model on tokens per day (TPD): Limit 200000, Used 199000, Requested 2500.'
    )
    r = reply(429, retry=retry)
    r.json = lambda: {'error': {'message': message, 'type': 'tokens', 'code': 'rate_limit_exceeded'}}
    return r


class DailyAllowance(Clocked):
    """Groq's free plan also limits each model per day: that is never waited for."""

    def test_a_used_up_day_is_reported_at_once_and_not_asked_again(self):
        with patch.object(http.requests, 'request', side_effect=[daily(), reply()]) as sent:
            for _ in range(2):
                with self.assertRaises(http.ServiceError) as caught:
                    http.request('POST', GROQ, json=chat('openai/gpt-oss-20b'))
                self.assertEqual(caught.exception.kind, 'daily_limit')
            http.request('POST', GROQ, json=chat('openai/gpt-oss-120b'))  # the other model reads on
        self.assertEqual(sent.call_count, 2)
        self.assertEqual(self.clock.sleeps, [])

    def test_the_explanation_is_plain(self):
        from receitas.errors import CATALOG

        self.assertIn('daily_limit', CATALOG)
        self.assertIn('limite', CATALOG['daily_limit'].title)

    def test_the_second_reading_moves_to_the_other_model(self):
        from receitas.config.defaults import DEFAULTS
        from receitas.services import groq

        asked = []

        def fake(method, url, **kwargs):
            asked.append(kwargs['json']['model'])
            if kwargs['json']['model'] == 'openai/gpt-oss-20b':
                raise http.ServiceError('daily_limit')
            return {'ok': True}

        with patch.object(groq, 'request', side_effect=fake):
            groq._second_reading({'model': 'x', 'messages': []}, 'openai/gpt-oss-20b', dict(DEFAULTS), 'k')
            groq._chat(dict(chat('openai/gpt-oss-120b')), dict(DEFAULTS), 'k')
        self.assertEqual(asked, ['openai/gpt-oss-20b', 'openai/gpt-oss-120b', 'openai/gpt-oss-120b'])

    def test_a_third_model_reads_when_two_have_used_up_their_day(self):
        from receitas.config.defaults import DEFAULTS
        from receitas.services import groq

        asked = []

        def fake(method, url, **kwargs):
            asked.append(kwargs['json']['model'])
            if len(asked) < 3:
                raise http.ServiceError('daily_limit')
            return {'ok': True}

        with patch.object(groq, 'request', side_effect=fake):
            groq._chat(dict(chat('qwen/qwen3.8-27b')), dict(DEFAULTS), 'k')
        self.assertEqual(asked, ['qwen/qwen3.8-27b', 'openai/gpt-oss-20b', 'openai/gpt-oss-120b'])

    def test_every_model_is_tried_once_and_then_it_is_explained(self):
        from receitas.config.defaults import DEFAULTS
        from receitas.services import groq

        with patch.object(groq, 'request', side_effect=http.ServiceError('daily_limit')) as sent:
            with self.assertRaises(http.ServiceError) as caught:
                groq._chat(dict(chat('openai/gpt-oss-20b')), dict(DEFAULTS), 'k')
        self.assertEqual((caught.exception.kind, sent.call_count), ('daily_limit', 2))

    def test_a_new_key_is_not_stopped_by_the_old_ones_day(self):
        def ask(key):
            return http.request('POST', GROQ, headers={'Authorization': key}, json=chat())

        with patch.object(http.requests, 'request', side_effect=[daily(), reply(), reply()]) as sent:
            for _ in range(2):
                with self.assertRaises(http.ServiceError):
                    ask('old')
            ask('new')
            ask('new')
        self.assertEqual(sent.call_count, 3)

    def test_a_request_waiting_for_its_turn_learns_the_day_is_over(self):
        http._allowance['m'] = http.Allowance(limit=8000, left=0, at=self.clock.now)
        http._daily_until['m'] = self.clock.now + 600
        with self.assertRaises(http.ServiceError) as caught:
            http._take_turn('m', 2000)
        self.assertEqual(caught.exception.kind, 'daily_limit')
        self.assertFalse(http._queues['m'], 'the turn is given up, so nobody waits behind it')
        self.assertEqual(self.clock.sleeps, [])

    def test_a_pause_asked_for_during_the_wait_for_a_turn_is_respected(self):
        model = 'openai/gpt-oss-20b'
        http._allowance[model] = http.Allowance(limit=8000, left=8000, at=self.clock.now)
        real, calls = http._take_turn, []

        def turn(*args):
            got = real(*args)
            calls.append(got)
            if len(calls) == 1:
                http._model_until[model] = self.clock.now + 5
            return got

        started = self.clock.now
        with (
            patch.object(http, '_take_turn', side_effect=turn),
            patch.object(http.requests, 'request', return_value=reply()) as sent,
        ):
            http.request('POST', GROQ, json=chat(model))
        self.assertEqual((sent.call_count, len(calls)), (1, 2))
        self.assertGreaterEqual(self.clock.now - started, 5)
        self.assertEqual(http._allowance[model].pending, 0, 'what the first turn set aside came back')

    def test_the_names_go_to_the_next_model_without_waiting(self):
        from receitas.services import groq

        names = '{"nomes": ["ovos", "leite"]}'
        answer = {'choices': [{'finish_reason': 'stop', 'message': {'content': names}}]}
        with patch.object(http.requests, 'request', side_effect=[daily(), reply()]) as sent:
            sent.side_effect = [
                daily(),
                SimpleNamespace(ok=True, status_code=200, headers={}, json=lambda: answer),
            ]
            self.assertEqual(groq.ingredient_names(['2 ovos', '1 xícara de leite'], 'k'), ['ovos', 'leite'])
        self.assertEqual(self.clock.sleeps, [])


class MoreRoom(Clocked):
    """Small extra requests go to the model with more room in its allowance."""

    MODELS = ('small', 'big')

    def allow(self, model, left):
        http._allowance[model] = http.Allowance(limit=8000, left=left, at=self.clock.now)

    def test_the_first_choice_stays_first_while_it_has_room(self):
        self.assertEqual(http.by_room(self.MODELS), ['small', 'big'])
        self.allow('small', 5000)
        self.allow('big', 8000)
        self.assertEqual(http.by_room(self.MODELS), ['small', 'big'])

    def test_a_full_model_or_a_long_line_goes_last(self):
        self.allow('small', 100)
        self.allow('big', 5000)
        self.assertEqual(http.by_room(self.MODELS), ['big', 'small'])
        self.allow('small', 5000)
        http._queues['small'] = http.deque([object()] * 4)
        self.assertEqual(http.by_room(self.MODELS), ['big', 'small'])

    def test_a_model_without_allowance_for_today_goes_last(self):
        http._daily_until['small'] = self.clock.now + 900
        self.allow('big', 0)
        self.assertEqual(http.by_room(self.MODELS), ['big', 'small'])

    def test_a_refused_request_waits_for_the_room_groq_says_it_needs(self):
        refused = reply(429, left=3000, retry=1)
        refused.json = lambda: {'error': {'message': 'Limit 8000, Used 5000, Requested 4600. Try again'}}
        started = self.clock.now
        with patch.object(http.requests, 'request', side_effect=[reply(left=3500), refused, reply()]):
            http.request('POST', GROQ, json=chat())
            http.request('POST', GROQ, json=chat())
        # From 3,000 free to 4,600 takes 12 seconds at 8,000 a minute.
        self.assertGreaterEqual(self.clock.now - started, 11.5)


class LighterQuestions(unittest.TestCase):
    """The AI reads the description without links and hashtags (a third of a typical one)."""

    DESCRIPTION = (
        'Bolo de cenoura fofinho\n'
        'Ingredientes:\n'
        '3 cenouras médias\n'
        'Instagram: https://www.instagram.com/exemplo\n'
        'https://youtu.be/abcdefghijk\n'
        '#bolo #receita #cenoura\n'
        'Veja também a cobertura de chocolate aqui no canal: https://www.youtube.com/watch?v=abc\n'
        '2 xícaras de açúcar\n'
    )

    def test_link_and_hashtag_lines_are_left_out_and_numbers_kept(self):
        from receitas.domain.extraction import model_lines, source_lines

        full = source_lines(self.DESCRIPTION)
        light = model_lines(self.DESCRIPTION)
        self.assertEqual(light[3], '3 cenouras médias')
        self.assertEqual(light[8], '2 xícaras de açúcar')
        self.assertNotIn(4, light)
        self.assertNotIn(5, light)
        self.assertNotIn(6, light)
        self.assertEqual(light[7], 'Veja também a cobertura de chocolate aqui no canal: (link)')
        self.assertTrue(set(light) <= set(full))

    def test_an_ingredient_with_a_shop_link_is_never_left_out(self):
        from receitas.domain.extraction import model_lines, validate_selection

        text = (
            '2 xícaras de farinha https://loja.example/abc\n'
            'Manteiga: https://loja.example/x\nsal (https://loja.example/sal)\n'
            'Meu Instagram: https://exemplo.com/a\nSite 👉 www.exemplo.com\nTikTok - https://exemplo.com/t'
        )
        self.assertEqual(
            model_lines(text), {1: '2 xícaras de farinha (link)', 2: 'Manteiga: (link)', 3: 'sal ((link))'}
        )
        raw = {
            'status': 'encontrada',
            'items': [{'line': 1, 'quote': '2 xícaras de farinha'}],
            'reason': '',
        }
        self.assertEqual(validate_selection(raw, text)['ingredients'], '2 xícaras de farinha')

    def test_quotes_are_still_checked_against_the_full_description(self):
        from receitas.domain.extraction import validate_selection

        raw = {'status': 'encontrada', 'items': [{'line': 3, 'quote': '3 cenouras médias'},
                                                 {'line': 8, 'quote': '2 xícaras de açúcar'}], 'reason': ''}  # fmt: skip
        result = validate_selection(raw, self.DESCRIPTION)
        self.assertEqual(result['ingredients'], '3 cenouras médias\n2 xícaras de açúcar')


class FakeGroq:
    """A token bucket like Groq's: refills evenly, counts a request when it is answered."""

    def __init__(self, clock, limit=8000):
        self.clock, self.limit, self.left, self.at = clock, limit, float(limit), clock.now
        self.refused = 0
        self.lock = threading.Lock()

    def __call__(self, method, url, **kwargs):
        body = kwargs['json']
        prompt = len(json.dumps(body['messages'], ensure_ascii=False)) / 3.6
        used = prompt + 300
        with self.lock:
            now = self.clock.now
            self.left = min(self.limit, self.left + (now - self.at) * self.limit / 60)
            self.at = now
            if self.left < prompt:
                self.refused += 1
                wait = (prompt - self.left) * 60 / self.limit
                return reply(429, left=int(self.left), retry=max(1, round(wait)))
            self.left -= used
            return reply(used=int(used), left=int(max(0, self.left)))


class Batch(Clocked):
    def test_a_batch_finishes_near_the_fastest_the_allowance_allows_without_a_single_pause(self):
        groq = FakeGroq(self.clock)
        paused = []
        sizes = [5600, 7000, 8400, 6300, 9100, 4900, 7700, 6600]  # characters, like real descriptions
        with patch.object(http.requests, 'request', side_effect=groq), http.waiting_notice(paused.append):
            for chars in sizes:
                http.request('POST', GROQ, json=chat('openai/gpt-oss-120b', chars))
        tokens = sum(n / 3.6 + 300 for n in sizes)
        fastest = (tokens - 8000) * 60 / 8000
        self.assertEqual(groq.refused, 0, 'no "slow down" answers')
        self.assertEqual(paused, [])
        self.assertLess(self.clock.now - 1000, fastest * 1.35 + 5)


if __name__ == '__main__':
    unittest.main()
