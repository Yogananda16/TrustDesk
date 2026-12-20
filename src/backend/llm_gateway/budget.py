"""A hard cap on tokens and dollars for one run (one question, one agent run)."""

from dataclasses import dataclass, field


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
