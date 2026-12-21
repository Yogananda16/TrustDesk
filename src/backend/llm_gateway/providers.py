"""One class per model provider. Each turns a request into an HTTP call (or, for
the fake, into a canned answer) and returns text plus token counts.

Providers know nothing about retries, budgets, or logging; the gateway does that.
"""

import re
from collections.abc import Callable, Sequence
from typing import Protocol

import httpx

from .types import Message, ProviderResult


class TransientError(Exception):
    """Worth retrying: timeout, dropped connection, 429, or a 5xx."""


class PermanentError(Exception):
    """Not worth retrying: a bad key, a bad request, an unknown model."""


class SetupError(PermanentError):
    """The provider refused this server's setup: an unknown model or a bad key (401/403/404).

    Retrying cannot help and the person asking cannot fix it; whoever runs the
    server has to change a setting.
    """


# Groq's (and OpenAI's) rate-limit headers. "requests" is the daily request
# allowance on Groq's free plan; "tokens" is the per-minute token allowance.
LIMIT_HEADERS = {
    "x-ratelimit-remaining-requests": "requests_left",
    "x-ratelimit-reset-requests": "requests_reset",
    "x-ratelimit-remaining-tokens": "tokens_left",
    "x-ratelimit-reset-tokens": "tokens_reset",
}
_SAFE_HEADER = re.compile(r"^[0-9a-z.]{1,20}$")


class RateLimited(TransientError):
    """HTTP 429. `retry_after_s` is the provider's own hint, when it sends one.

    `limits` holds the remaining-allowance headers, and the message carries them,
    so a log line says which allowance ran out.
    """

    def __init__(
        self, retry_after_s: float | None = None, code: str = "", limits: dict | None = None
    ):
        self.retry_after_s = retry_after_s
        self.code = code
        self.limits = limits or {}
        parts = ["HTTP 429", code, *(f"{k}={v}" for k, v in self.limits.items())]
        if retry_after_s is not None:
            parts.append(f"retry_after={retry_after_s:g}s")
        super().__init__(" ".join(p for p in parts if p))

    @property
    def daily_allowance_used(self) -> bool:
        """True when the request allowance (daily on Groq's free plan) is spent."""
        return self.limits.get("requests_left") == "0"


def _limits(response: httpx.Response) -> dict:
    found = {}
    for header, name in LIMIT_HEADERS.items():
        value = response.headers.get(header, "").strip().lower()
        if value and _SAFE_HEADER.match(value):
            found[name] = value
    return found


def _retry_after(response: httpx.Response) -> float | None:
    """The Retry-After header in seconds. The HTTP-date form is ignored."""
    try:
        value = float(response.headers.get("retry-after", ""))
    except ValueError:
        return None
    return value if value >= 0 else None


class Provider(Protocol):
    name: str
    model: str

    def complete(
        self, system: str, messages: Sequence[Message], max_tokens: int, timeout_s: float
    ) -> ProviderResult: ...


_SAFE_CODE = re.compile(r"^[a-z0-9_.-]{1,40}$")


def _error_code(response: httpx.Response) -> str:
    """The provider's short error code, such as `model_not_found`, or "".

    Only a code that looks like an identifier is kept. The error *message* is
    never used: it can echo the prompt or the model name back.
    """
    try:
        error = response.json().get("error", {})
    except (ValueError, AttributeError):
        return ""
    if not isinstance(error, dict):
        return ""
    for key in ("code", "type"):
        value = error.get(key)
        if isinstance(value, str) and _SAFE_CODE.match(value):
            return value
    return ""


def _raise_for_status(response: httpx.Response) -> None:
    code = response.status_code
    if code < 400:
        return
    # The status and the provider's error code go in the error; never the body.
    reason = f"HTTP {code} {_error_code(response)}".strip()
    if code == 429:
        raise RateLimited(_retry_after(response), _error_code(response), _limits(response))
    if code >= 500:
        raise TransientError(reason)
    if code in (401, 403, 404):
        raise SetupError(reason)
    raise PermanentError(reason)


def _post(client: httpx.Client, url: str, headers: dict, body: dict, timeout_s: float) -> dict:
    try:
        response = client.post(url, headers=headers, json=body, timeout=timeout_s)
    except (httpx.TimeoutException, httpx.TransportError) as exc:
        raise TransientError(type(exc).__name__) from exc
    _raise_for_status(response)
    return response.json()


class AnthropicProvider:
    name = "anthropic"
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self.model = model
        self._key = api_key
        self._client = client or httpx.Client()

    def complete(self, system, messages, max_tokens, timeout_s) -> ProviderResult:
        data = _post(
            self._client,
            self.URL,
            {"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [{"role": m.role, "content": m.content} for m in messages],
            },
            timeout_s,
        )
        text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        usage = data["usage"]
        return ProviderResult(text, usage["input_tokens"], usage["output_tokens"])


class OpenAIChatProvider:
    """Any host that speaks the OpenAI chat-completions format (Groq, xAI)."""

    name = "openai-compatible"
    URL = ""

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
        url: str | None = None,
    ):
        self.model = model
        self._key = api_key
        self._client = client or httpx.Client()
        self._url = url or self.URL

    def _extra(self, max_tokens: int) -> dict:
        """Provider-specific request fields. None by default."""
        return {"max_tokens": max_tokens}

    def complete(self, system, messages, max_tokens, timeout_s) -> ProviderResult:
        data = _post(
            self._client,
            self._url,
            {"Authorization": f"Bearer {self._key}"},
            {
                "model": self.model,
                **self._extra(max_tokens),
                "messages": [{"role": "system", "content": system}]
                + [{"role": m.role, "content": m.content} for m in messages],
            },
            timeout_s,
        )
        usage = data["usage"]
        return ProviderResult(
            data["choices"][0]["message"]["content"],
            usage["prompt_tokens"],
            usage["completion_tokens"],
        )


class GroqProvider(OpenAIChatProvider):
    """Groq. Its free plan serves the gpt-oss models, which reason before answering.

    For those, reasoning is kept short and out of the reply, and the token limit
    gets headroom for it: the Ask router allows a 50-token answer, which
    reasoning alone could use up, leaving an empty reply (decision 0024).
    """

    name = "groq"
    URL = "https://api.groq.com/openai/v1/chat/completions"
    REASONING_PREFIX = "openai/gpt-oss"
    REASONING_HEADROOM = 384

    def _extra(self, max_tokens: int) -> dict:
        if not self.model.startswith(self.REASONING_PREFIX):
            return {"max_tokens": max_tokens}
        return {
            "max_tokens": max_tokens + self.REASONING_HEADROOM,
            "reasoning_effort": "low",
            "include_reasoning": False,
        }


class XAIProvider(OpenAIChatProvider):
    """xAI's Grok models through their chat-completions endpoint (decision 0023).

    The base URL is a setting because xAI has moved hosts before; the default is
    the one their docs give today.
    """

    name = "xai"
    URL = "https://api.grok.com/v1/chat/completions"


class FakeProvider:
    """A model for tests and offline runs: no network, no key, fully predictable.

    `script` is a list of answers (strings) or exceptions, used in order and then
    repeated from the last one. `responder` instead computes an answer from the
    prompt. Token counts are a rough word count, enough to exercise the budget.
    """

    name = "fake"
    model = "fake-model"

    def __init__(
        self,
        script: Sequence[str | Exception] = ("ok",),
        responder: Callable[[str, Sequence[Message]], str] | None = None,
    ):
        self._script = list(script)
        self._responder = responder
        self.calls: list[tuple[str, list[Message]]] = []

    def complete(self, system, messages, max_tokens, timeout_s) -> ProviderResult:
        self.calls.append((system, list(messages)))
        if self._responder is not None:
            text = self._responder(system, messages)
        else:
            item = self._script[min(len(self.calls), len(self._script)) - 1]
            if isinstance(item, Exception):
                raise item
            text = item
        in_tokens = len(system.split()) + sum(len(m.content.split()) for m in messages)
        return ProviderResult(text, in_tokens, min(len(text.split()), max_tokens))
