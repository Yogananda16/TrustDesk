"""One class per model provider. Each turns a request into an HTTP call (or, for
the fake, into a canned answer) and returns text plus token counts.

Providers know nothing about retries, budgets, or logging; the gateway does that.
"""

from collections.abc import Callable, Sequence
from typing import Protocol

import httpx

from .types import Message, ProviderResult


class TransientError(Exception):
    """Worth retrying: timeout, dropped connection, 429, or a 5xx."""


class PermanentError(Exception):
    """Not worth retrying: a bad key, a bad request, an unknown model."""


class RateLimited(TransientError):
    """HTTP 429. `retry_after_s` is the provider's own hint, when it sends one."""

    def __init__(self, retry_after_s: float | None = None):
        super().__init__("HTTP 429")
        self.retry_after_s = retry_after_s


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


def _raise_for_status(response: httpx.Response) -> None:
    code = response.status_code
    if code < 400:
        return
    # Only the status code goes in the error, never the body: bodies can echo the prompt.
    if code == 429:
        raise RateLimited(_retry_after(response))
    if code >= 500:
        raise TransientError(f"HTTP {code}")
    raise PermanentError(f"HTTP {code}")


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

    def complete(self, system, messages, max_tokens, timeout_s) -> ProviderResult:
        data = _post(
            self._client,
            self._url,
            {"Authorization": f"Bearer {self._key}"},
            {
                "model": self.model,
                "max_tokens": max_tokens,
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
    name = "groq"
    URL = "https://api.groq.com/openai/v1/chat/completions"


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
