import unittest
from types import SimpleNamespace
from unittest.mock import patch

from receitas.services import http as services


class RateLimitTests(unittest.TestCase):
    def tearDown(self):
        with services._gate_lock:
            services._groq_until = 0

    def test_shared_retry_after(self):
        now = [100.0]
        delays = []

        def sleep(n):
            delays.append(n)
            now[0] += n

        limited = SimpleNamespace(ok=False, status_code=429, headers={'Retry-After': '3'})
        success = SimpleNamespace(ok=True, json=lambda: {'ok': True})
        with (
            patch.object(services.time, 'monotonic', side_effect=lambda: now[0]),
            patch.object(services.time, 'sleep', side_effect=sleep),
            patch.object(services.random, 'uniform', return_value=0.0),
            patch.object(services.requests, 'request', side_effect=[limited, success]),
        ):
            self.assertEqual(services.request('POST', 'https://api.groq.com/test'), {'ok': True})
        self.assertEqual(delays, [3.0])
        self.assertEqual(services._groq_until, 103.0)

    def test_long_rate_limit_blocks_subsequent_workers(self):
        limited = SimpleNamespace(ok=False, status_code=429, headers={'Retry-After': '120'})
        with (
            patch.object(services.time, 'monotonic', return_value=100.0),
            patch.object(services.random, 'uniform', return_value=0.0),
            patch.object(services.requests, 'request', return_value=limited) as req,
        ):
            with self.assertRaises(services.ServiceError):
                services.request('POST', 'https://api.groq.com/test')
            with self.assertRaises(services.ServiceError):
                services.request('POST', 'https://api.groq.com/test')
            self.assertEqual(req.call_count, 1)
            self.assertEqual(services._groq_until, 220.0)
