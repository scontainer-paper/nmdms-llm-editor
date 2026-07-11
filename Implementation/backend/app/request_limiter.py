from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Mapping


BUSY_MESSAGE = "The LLM service is currently busy. Please try again later."
IP_RATE_LIMIT_MESSAGE = "Only one LLM request is allowed from the same IP address every two minutes. Please try again later."


class RequestLimitError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 429) -> None:
        super().__init__(message)
        self.status_code = status_code


class LLMRequestLimiter:
    def __init__(
        self,
        *,
        max_active: int = 2,
        per_ip_window_seconds: float = 120.0,
        now: Callable[[], float] | None = None,
    ) -> None:
        self.max_active = max_active
        self.per_ip_window_seconds = per_ip_window_seconds
        self._now = now or time.monotonic
        self._lock = threading.Lock()
        self._active = 0
        self._last_started_by_ip: dict[str, float] = {}

    def acquire(self, client_ip: str) -> "LLMRequestPermit":
        client_ip = client_ip.strip() or "unknown"
        now = self._now()
        with self._lock:
            self._prune(now)
            last_started = self._last_started_by_ip.get(client_ip)
            if last_started is not None and now - last_started < self.per_ip_window_seconds:
                raise RequestLimitError(IP_RATE_LIMIT_MESSAGE)
            if self._active >= self.max_active:
                raise RequestLimitError(BUSY_MESSAGE)
            self._active += 1
            self._last_started_by_ip[client_ip] = now
        return LLMRequestPermit(self)

    def release(self) -> None:
        with self._lock:
            self._active = max(0, self._active - 1)

    def _prune(self, now: float) -> None:
        expired = [
            client_ip
            for client_ip, last_started in self._last_started_by_ip.items()
            if now - last_started >= self.per_ip_window_seconds
        ]
        for client_ip in expired:
            self._last_started_by_ip.pop(client_ip, None)


@dataclass
class LLMRequestPermit:
    _limiter: LLMRequestLimiter
    _released: bool = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        self._limiter.release()

    def __enter__(self) -> "LLMRequestPermit":
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.release()


llm_request_limiter = LLMRequestLimiter()


def acquire_llm_request(client_ip: str) -> LLMRequestPermit:
    return llm_request_limiter.acquire(client_ip)


def get_client_ip_from_meta(meta: Mapping[str, str]) -> str:
    forwarded_for = meta.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return meta.get("REMOTE_ADDR", "unknown")
