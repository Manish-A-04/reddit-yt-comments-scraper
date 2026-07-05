"""
Adaptive rate limiter with jitter and exponential backoff.
Prevents detection by avoiding predictable request timing.
"""

from __future__ import annotations

import asyncio
import random
import time
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class RateLimiter:
    """
    Token-bucket style rate limiter with random jitter.
    Each platform should have its own instance.
    """
    min_delay: float = 2.0      # seconds
    max_delay: float = 5.0      # seconds
    backoff_base: float = 2.0   # exponential backoff multiplier
    backoff_max: float = 120.0  # max backoff seconds (2 min)

    _last_request_time: float = field(default=0.0, init=False, repr=False)
    _consecutive_errors: int = field(default=0, init=False, repr=False)

    async def wait(self) -> None:
        """
        Wait a random delay since the last request.
        Adds jitter based on consecutive error count.
        """
        now = time.monotonic()
        elapsed = now - self._last_request_time

        # Base random delay
        base_delay = random.uniform(self.min_delay, self.max_delay)

        # If we've had recent errors, apply exponential backoff on top
        if self._consecutive_errors > 0:
            backoff = min(
                self.backoff_base ** self._consecutive_errors,
                self.backoff_max,
            )
            # Add some jitter to backoff so multiple workers don't thunderherd
            backoff += random.uniform(0, backoff * 0.3)
            base_delay = max(base_delay, backoff)
            logger.debug(
                f"Backoff active (errors={self._consecutive_errors}): "
                f"waiting {base_delay:.1f}s"
            )

        wait_time = max(0.0, base_delay - elapsed)
        if wait_time > 0:
            await asyncio.sleep(wait_time)

        self._last_request_time = time.monotonic()

    def record_success(self) -> None:
        """Reset error counter after a successful request."""
        self._consecutive_errors = 0

    def record_error(self) -> None:
        """Increment error counter to trigger longer backoff."""
        self._consecutive_errors += 1
        logger.debug(f"Rate limiter error count: {self._consecutive_errors}")

    def reset(self) -> None:
        """Full reset (e.g. on session restart)."""
        self._consecutive_errors = 0
        self._last_request_time = 0.0


class PlatformRateLimiters:
    """Container holding separate limiters per platform."""

    def __init__(self, min_delay: float = 2.0, max_delay: float = 5.0) -> None:
        self.reddit = RateLimiter(min_delay=min_delay, max_delay=max_delay)
        self.youtube = RateLimiter(
            min_delay=min_delay * 1.5,   # YouTube is stricter
            max_delay=max_delay * 1.5,
        )
