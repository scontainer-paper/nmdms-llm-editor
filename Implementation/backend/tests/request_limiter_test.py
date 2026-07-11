from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.request_limiter import BUSY_MESSAGE, IP_RATE_LIMIT_MESSAGE, LLMRequestLimiter, RequestLimitError, get_client_ip_from_meta


class FakeClock:
    def __init__(self) -> None:
        self.value = 0.0

    def now(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class RequestLimiterTest(unittest.TestCase):
    def test_rejects_more_than_two_active_requests(self) -> None:
        clock = FakeClock()
        limiter = LLMRequestLimiter(max_active=2, per_ip_window_seconds=120, now=clock.now)

        first = limiter.acquire("10.0.0.1")
        second = limiter.acquire("10.0.0.2")
        with self.assertRaises(RequestLimitError) as raised:
            limiter.acquire("10.0.0.3")

        self.assertEqual(str(raised.exception), BUSY_MESSAGE)
        first.release()
        third = limiter.acquire("10.0.0.3")

        second.release()
        third.release()

    def test_rejects_same_ip_within_two_minutes(self) -> None:
        clock = FakeClock()
        limiter = LLMRequestLimiter(max_active=2, per_ip_window_seconds=120, now=clock.now)

        first = limiter.acquire("10.0.0.1")
        first.release()
        with self.assertRaises(RequestLimitError) as raised:
            limiter.acquire("10.0.0.1")

        self.assertEqual(str(raised.exception), IP_RATE_LIMIT_MESSAGE)
        clock.advance(120)
        second = limiter.acquire("10.0.0.1")
        second.release()

    def test_client_ip_uses_first_forwarded_for_value(self) -> None:
        self.assertEqual(
            get_client_ip_from_meta(
                {
                    "HTTP_X_FORWARDED_FOR": "203.0.113.1, 10.0.0.2",
                    "REMOTE_ADDR": "127.0.0.1",
                }
            ),
            "203.0.113.1",
        )
        self.assertEqual(get_client_ip_from_meta({"REMOTE_ADDR": "127.0.0.1"}), "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
