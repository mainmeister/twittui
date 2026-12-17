"""Thread-safe sliding-window rate limiter for TWiT REST API calls."""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import os
import math
import threading
import time
from typing import Any, Callable, Iterator

import requests

from twittui.logging_config import get_logger

_logger = get_logger("rate_limiter")
MAX_RETRY_AFTER_SECONDS = 30.0


class ApiRateLimiter:
    """Limit API request starts across all threads in this process."""

    def __init__(
        self,
        rate_limit: int | Callable[[], int] | None = 5,
        http_get_provider: Callable[[], Callable[..., Any]] | None = None,
    ) -> None:
        self.timestamps: deque[float] = deque()
        self.lock = threading.Lock()
        self.wait_callback: Callable[[bool], Any] | None = None
        self.rate_limit = rate_limit
        self._http_get_provider = http_get_provider
        self._local = threading.local()
        self._cooldown_until = 0.0

    @contextmanager
    def suppress_wait_notifications(self) -> Iterator[None]:
        """Suppress modal wait callbacks on the current thread while preserving rate limiting."""
        prev = getattr(self._local, "suppress_wait", False)
        self._local.suppress_wait = True
        try:
            yield
        finally:
            self._local.suppress_wait = prev

    def _sleep(self, delay: float) -> None:
        time.sleep(delay)

    def _resolve_http_get(self) -> Callable[..., Any]:
        if callable(self._http_get_provider):
            return self._http_get_provider()
        return requests.get

    @staticmethod
    def _retry_after_seconds(response: Any) -> float:
        """Return a safe wait based on Retry-After, defaulting to one minute."""
        headers = getattr(response, "headers", {})
        retry_after = headers.get("Retry-After") if hasattr(headers, "get") else None
        if retry_after is None:
            return 60.0
        try:
            delay = float(retry_after)
            return max(0.0, delay) if math.isfinite(delay) else 60.0
        except (TypeError, ValueError):
            try:
                retry_at = parsedate_to_datetime(str(retry_after))
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                delay = (retry_at - datetime.now(timezone.utc)).total_seconds()
                return max(0.0, delay) if math.isfinite(delay) else 60.0
            except (TypeError, ValueError, OverflowError):
                _logger.debug("Invalid Retry-After response header %r; waiting 60 seconds", retry_after)
                return 60.0

    def get_rate_limit(self) -> int:
        if callable(self.rate_limit):
            try:
                val = int(self.rate_limit())
                return val if val > 0 else 5
            except (ValueError, TypeError):
                _logger.debug("Invalid callable rate_limit result; defaulting to 5", exc_info=True)
                return 5
        if self.rate_limit is not None:
            try:
                val = int(self.rate_limit)
                return val if val > 0 else 5
            except (ValueError, TypeError):
                _logger.debug("Invalid configured rate_limit; checking env vars", exc_info=True)
        env_val = (
            os.getenv("twitapiratelimit")
            or os.getenv("TWITAPIRATELIMIT")
            or os.getenv("twitclubratelimit")
            or os.getenv("TWITCLUBRATELIMIT")
            or os.getenv("TWIT_API_RATE_LIMIT")
        )
        if env_val:
            try:
                val = int(env_val)
                return val if val > 0 else 5
            except ValueError:
                _logger.debug("Invalid env rate limit %r; defaulting to 5", env_val)
        return 5

    def get(self, url: str, **kwargs: Any) -> Any:
        callback = None if getattr(self._local, "suppress_wait", False) else self.wait_callback
        if callback:
            callback(True)
        try:
            return self._get(url, **kwargs)
        finally:
            if callback:
                callback(False)

    def _get(self, url: str, **kwargs: Any) -> Any:
        with self.lock:
            retried = False
            http_get = self._resolve_http_get()
            while True:
                now = time.monotonic()
                while self.timestamps and now - self.timestamps[0] >= 60:
                    self.timestamps.popleft()
                delay = max(0.0, 1.0 - (now - self.timestamps[-1])) if self.timestamps else 0.0
                limit = self.get_rate_limit()
                if len(self.timestamps) >= limit:
                    delay = max(delay, 60.0 - (now - self.timestamps[0]))
                delay = max(delay, self._cooldown_until - now)
                if delay <= 0:
                    self.timestamps.append(now)
                    response = http_get(url, **kwargs)
                    body = getattr(response, "text", "")
                    body_str = body.lower() if isinstance(body, str) else ""
                    reason_str = str(getattr(response, "reason", "")).lower()
                    if response.status_code == 429:
                        retry_after = self._retry_after_seconds(response)
                        now_current = time.monotonic()
                        cooldown = min(retry_after, MAX_RETRY_AFTER_SECONDS)
                        self._cooldown_until = max(self._cooldown_until, now_current + cooldown)
                        if not retried and retry_after <= MAX_RETRY_AFTER_SECONDS:
                            retried = True
                            self._sleep(retry_after)
                            continue
                    if (
                        not retried
                        and response.status_code == 500
                        and "usage limits are exceeded" in body_str
                    ):
                        retried = True
                        now_current = time.monotonic()
                        latest_timestamp = self.timestamps[-1] if self.timestamps else now_current
                        wait_time = max(0.0, 10.0 - (now_current - latest_timestamp))
                        self._sleep(wait_time if wait_time > 0 else 10.0)
                        continue
                    if (
                        not retried
                        and response.status_code == 403
                        and (
                            "request blocked" in body_str
                            or "request blocked" in reason_str
                            or "rate limit" in body_str
                            or "usage limit" in body_str
                        )
                    ):
                        retried = True
                        now_current = time.monotonic()
                        latest_timestamp = self.timestamps[-1] if self.timestamps else now_current
                        wait_time = max(0.0, 10.0 - (now_current - latest_timestamp))
                        self._sleep(wait_time if wait_time > 0 else 10.0)
                        continue
                    return response
                self._sleep(delay)
