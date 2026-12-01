"""A service asking us to slow down is waited for and asked again; the recipe is never skipped
for a temporary pause, and Pausar/closing still stops the wait at once."""

import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from receitas.services import http as services


def limited(seconds=None, status=429, reasons=None):
    headers = {'Retry-After': str(seconds)} if seconds is not None else {}
    body = {'error': {'errors': [{'reason': r} for r in (reasons or [])]}}
    return SimpleNamespace(ok=False, status_code=status, headers=headers, json=lambda: body)


SUCCESS = SimpleNamespace(ok=True, json=lambda: {'ok': True})


class FakeClock:
    """time.monotonic/time.sleep that advance instantly, recording every sleep."""

    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, n):
        self.sleeps.append(n)
        self.now += n


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        for target, value in (
            ('monotonic', self.clock.monotonic),
            ('sleep', self.clock.sleep),
        ):
            p = patch.object(services.time, target, side_effect=value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(services.random, 'uniform', return_value=0.0)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        with services._gate_lock:
            services._groq_until = 0
            services._model_until.clear()

    def answers(self, *replies):
        return patch.object(services.requests, 'request', side_effect=list(replies))

    def test_shared_retry_after_is_waited_in_short_slices(self):
        with self.answers(limited(3), SUCCESS):
            self.assertEqual(services.request('POST', 'https://api.groq.com/test'), {'ok': True})
        self.assertAlmostEqual(sum(self.clock.sleeps), 3.0)
        self.assertLessEqual(max(self.clock.sleeps), services.SLICE + 1e-9)
        self.assertEqual(services._groq_until, 103.0)

    def test_long_pauses_are_waited_out_until_it_works(self):
        with self.answers(limited(120), limited(120), limited(), SUCCESS) as req:
            self.assertEqual(services.request('POST', 'https://api.groq.com/test'), {'ok': True})
        self.assertEqual(req.call_count, 4)
        self.assertGreaterEqual(sum(self.clock.sleeps), 242)  # 120 + 120 + the backoff, never skipped

    def test_without_retry_after_the_backoff_grows(self):
        with self.answers(limited(), limited(), limited(), SUCCESS):
            services.request('GET', 'https://www.googleapis.com/youtube/v3/videos')
        self.assertAlmostEqual(sum(self.clock.sleeps), 2 + 4 + 8)

    def test_youtube_per_user_rate_limit_waits_but_a_used_up_quota_does_not(self):
        url = 'https://www.googleapis.com/youtube/v3/videos'
        with self.answers(limited(5, 403, ['userRateLimitExceeded']), SUCCESS):
            self.assertEqual(services.request('GET', url), {'ok': True})
        with (
            self.answers(limited(None, 403, ['quotaExceeded'])) as req,
            self.assertRaises(services.ServiceError) as caught,
        ):
            services.request('GET', url)
        self.assertEqual((caught.exception.kind, req.call_count), ('quota', 1))

    def test_gives_up_only_after_the_patience_runs_out(self):
        replies = [limited(60)] * 20
        with self.answers(*replies) as req, self.assertRaises(services.ServiceError) as caught:
            services.request('POST', 'https://api.groq.com/test')
        self.assertEqual(caught.exception.kind, 'busy')
        self.assertLessEqual(sum(self.clock.sleeps), services.RATE_LIMIT_PATIENCE)
        self.assertGreaterEqual(sum(self.clock.sleeps), services.RATE_LIMIT_PATIENCE - 61)
        self.assertGreater(req.call_count, 5)

    def test_a_wait_longer_than_the_patience_is_reported_at_once_and_shared(self):
        with self.answers(limited(3600)) as req:
            with self.assertRaises(services.ServiceError):
                services.request('POST', 'https://api.groq.com/test')
            with self.assertRaises(services.ServiceError):  # the next worker doesn't knock again
                services.request('POST', 'https://api.groq.com/test')
        self.assertEqual(req.call_count, 1)
        self.assertEqual(self.clock.sleeps, [])

    def test_permanent_refusals_are_not_retried(self):
        with self.answers(limited(None, 401)) as req, self.assertRaises(services.ServiceError) as caught:
            services.request('POST', 'https://api.groq.com/test')
        self.assertEqual((caught.exception.kind, req.call_count), ('groq_key_invalid', 1))

    def test_the_card_hears_about_the_wait(self):
        heard = []
        with self.answers(limited(30), SUCCESS), services.waiting_notice(heard.append):
            services.request('POST', 'https://api.groq.com/test')
        self.assertEqual(len(heard), 1)
        self.assertAlmostEqual(heard[0], 30, delta=1)


class PauseWhileWaiting(unittest.TestCase):
    """Real clock: Pausar during a long wait stops it within a fraction of a second."""

    def tearDown(self):
        with services._gate_lock:
            services._groq_until = 0

    def test_pause_interrupts_the_wait(self):
        cancel = threading.Event()
        threading.Timer(0.3, cancel.set).start()
        started = time.monotonic()
        with (
            patch.object(services.requests, 'request', return_value=limited(120)),
            self.assertRaises(services.Cancelled),
        ):
            services.request('POST', 'https://api.groq.com/test', cancel=cancel)
        self.assertLess(time.monotonic() - started, 1.5)


if __name__ == '__main__':
    unittest.main()
