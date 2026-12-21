"""Spending caps: tokens and dollars for one run (one question), and requests per day."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime


class BudgetExceeded(Exception):
    """Raised before a call that could push the run past its cap."""


@dataclass
class RunBudget:
    max_tokens: int
    max_usd: float
    used_tokens: int = field(default=0, init=False)
    used_usd: float = field(default=0.0, init=False)

    def check(self, worst_case_tokens: int) -> None:
        """Refuse a call that might not fit, before any money is spent.

        worst_case_tokens is the request's own ceiling (its max output tokens),
        so a single call cannot overshoot by more than the input it sent.
        """
        if self.used_usd >= self.max_usd:
            raise BudgetExceeded(f"spend cap reached (${self.used_usd:.4f} of ${self.max_usd})")
        if self.used_tokens + worst_case_tokens > self.max_tokens:
            raise BudgetExceeded(
                f"token cap would be passed ({self.used_tokens} used, "
                f"{worst_case_tokens} requested, cap {self.max_tokens})"
            )

    def record(self, tokens: int, usd: float) -> None:
        self.used_tokens += tokens
        self.used_usd += usd


class DailyCallCap:
    """At most `limit` model requests per UTC day, across every caller.

    Each attempt counts, retries included, because that is what a provider's own
    daily allowance counts. In memory, so a restart resets it (decision 0028).
    """

    def __init__(self, limit: int, today: Callable[[], date] | None = None):
        self.limit = limit
        self._today = today or (lambda: datetime.now(UTC).date())
        self._day: date | None = None
        self.used = 0
        self._lock = threading.Lock()

    def take(self) -> bool:
        """Count one request. False (and nothing counted) once today's cap is reached."""
        if self.limit <= 0:
            return True
        with self._lock:
            today = self._today()
            if today != self._day:
                self._day, self.used = today, 0
            if self.used >= self.limit:
                return False
            self.used += 1
            return True
