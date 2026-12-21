"""The gateway: timeout, retry with backoff, spend cap, and a log line per call."""

import logging
import random
import time
from collections.abc import Callable, Sequence

from backend.core.config import Settings

from .budget import DailyCallCap, RunBudget
from .pricing import cost_usd
from .providers import (
    AnthropicProvider,
    FakeProvider,
    GroqProvider,
    PermanentError,
    Provider,
    RateLimited,
    SetupError,
    TransientError,
    XAIProvider,
)
from .types import LLMResponse, Message

log = logging.getLogger("trustdesk.llm")


class LLMError(Exception):
    """The call failed for good (after retries, or because retrying cannot help)."""


class ModelBusy(LLMError):
    """The provider kept rate-limiting. Worth trying again later, not right now.

    Free tiers (Groq's in particular) cap requests and tokens per minute, so
    this is an expected answer, not an outage.
    """


class ModelOutOfAllowance(ModelBusy):
    """The provider's request allowance for the day (or a long window) is used up.

    Seen as a 429 whose remaining-requests header is 0, or whose Retry-After is
    longer than a minute. Waiting a moment will not help, so the reply says so.
    """


class DailyCapReached(ModelOutOfAllowance):
    """This server's own daily request cap (TRUSTDESK_LLM_DAILY_CALL_CAP) is used up.

    Nothing was sent. It keeps a public demo inside the provider's free allowance
    and a known cost, whoever is asking.
    """


class ModelSetupError(LLMError):
    """The provider refused the model name or the key. A server setting must change."""


# Longest the gateway will wait on one Retry-After, and in total for one call,
# before giving up on this question. A person is waiting on the page. Groq's
# per-minute token allowance usually clears within these limits.
MAX_RETRY_AFTER_S = 20.0
MAX_TOTAL_WAIT_S = 30.0
# A Retry-After longer than this is not a per-minute limit.
LONG_WAIT_S = 60.0


class Gateway:
    def __init__(
        self,
        provider: Provider,
        *,
        timeout_s: float = 30.0,
        max_retries: int = 3,
        backoff_base_s: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
        daily_cap: DailyCallCap | None = None,
    ):
        self.provider = provider
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self._sleep = sleep
        self.daily_cap = daily_cap

    def complete(
        self,
        system: str,
        messages: Sequence[Message],
        *,
        budget: RunBudget,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        budget.check(max_tokens)  # raises BudgetExceeded before anything is sent
        started = time.monotonic()
        attempts = 0
        waited = 0.0
        while True:
            attempts += 1
            if self.daily_cap is not None and not self.daily_cap.take():
                self._log_failure(attempts, started, "daily call cap reached")
                raise DailyCapReached(f"daily cap of {self.daily_cap.limit} requests reached")
            try:
                result = self.provider.complete(system, messages, max_tokens, self.timeout_s)
                break
            except SetupError as exc:
                self._log_failure(attempts, started, str(exc))
                raise ModelSetupError(f"{self.provider.name} refused the setup: {exc}") from exc
            except PermanentError as exc:
                self._log_failure(attempts, started, str(exc))
                raise LLMError(f"{self.provider.name} refused the call: {exc}") from exc
            except TransientError as exc:
                limited = isinstance(exc, RateLimited)
                hint = exc.retry_after_s if limited else None
                if limited and (exc.daily_allowance_used or (hint or 0) > LONG_WAIT_S):
                    self._log_failure(attempts, started, str(exc))
                    raise ModelOutOfAllowance(f"{self.provider.name}: allowance used up") from exc
                # Exponential backoff with jitter: 0.5s, 1s, 2s ... each plus up to 25%,
                # or the provider's own Retry-After when that is longer.
                delay = self.backoff_base_s * 2 ** (attempts - 1) * (1 + random.random() * 0.25)
                delay = max(delay, hint or 0.0)
                too_long = delay > MAX_RETRY_AFTER_S or waited + delay > MAX_TOTAL_WAIT_S
                if attempts > self.max_retries or too_long:
                    self._log_failure(attempts, started, str(exc))
                    if limited:
                        raise ModelBusy(f"{self.provider.name} is rate-limiting") from exc
                    raise LLMError(f"{self.provider.name} failed after {attempts} tries") from exc
                waited += delay
                self._sleep(delay)

        cost = cost_usd(self.provider.model, result.input_tokens, result.output_tokens)
        budget.record(result.input_tokens + result.output_tokens, cost)
        response = LLMResponse(
            text=result.text,
            provider=self.provider.name,
            model=self.provider.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=cost,
            latency_s=time.monotonic() - started,
            attempts=attempts,
        )
        # Counts and timing only. The prompt and the answer are never logged.
        log.info(
            "llm_call provider=%s model=%s in=%d out=%d cost_usd=%.6f latency_s=%.3f attempts=%d",
            response.provider,
            response.model,
            response.input_tokens,
            response.output_tokens,
            response.cost_usd,
            response.latency_s,
            attempts,
        )
        return response

    def _log_failure(self, attempts: int, started: float, reason: str) -> None:
        log.warning(
            "llm_call_failed provider=%s model=%s attempts=%d latency_s=%.3f reason=%s",
            self.provider.name,
            self.provider.model,
            attempts,
            time.monotonic() - started,
            reason,
        )


def build_gateway(settings: Settings) -> tuple[Gateway, RunBudget]:
    """Pick the provider from config. Returns a gateway and a fresh per-run budget."""
    name = settings.llm_provider
    if name == "fake":
        provider: Provider = FakeProvider()
    elif name == "anthropic":
        key = settings.anthropic_api_key
        if key is None:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        provider = AnthropicProvider(key.get_secret_value(), settings.llm_model)
    elif name == "groq":
        key = settings.groq_api_key
        if key is None:
            raise LLMError("GROQ_API_KEY is not set")
        provider = GroqProvider(key.get_secret_value(), settings.llm_model)
    elif name == "xai":
        key = settings.xai_api_key
        if key is None:
            raise LLMError("XAI_API_KEY is not set")
        url = settings.xai_base_url.rstrip("/") + "/chat/completions"
        provider = XAIProvider(key.get_secret_value(), settings.llm_model, url=url)
    else:
        raise LLMError(f"unknown TRUSTDESK_LLM_PROVIDER: {name!r}")
    gateway = Gateway(
        provider,
        timeout_s=settings.llm_timeout_s,
        max_retries=settings.llm_max_retries,
        daily_cap=DailyCallCap(settings.llm_daily_call_cap),
    )
    return gateway, RunBudget(settings.llm_run_token_cap, settings.llm_run_usd_cap)
