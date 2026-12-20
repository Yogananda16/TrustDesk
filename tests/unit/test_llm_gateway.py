"""The model gateway: retries, caps, provider parsing, and key handling.

No test here touches the network: providers get an httpx MockTransport.
"""

import logging

import httpx
import pytest

from backend.core.config import Settings
from backend.llm_gateway import (
    BudgetExceeded,
    FakeProvider,
    Gateway,
    LLMError,
    Message,
    RunBudget,
    build_gateway,
)
from backend.llm_gateway.pricing import cost_usd
from backend.llm_gateway.providers import AnthropicProvider, GroqProvider, TransientError

HELLO = [Message("user", "hello there")]


def make(provider, **kw):
    sleeps: list[float] = []
    kw.setdefault("sleep", sleeps.append)
    return Gateway(provider, **kw), sleeps


def budget(tokens=10_000, usd=1.0):
    return RunBudget(tokens, usd)


def test_fake_model_answers_and_reports_usage():
    gw, _ = make(FakeProvider(["a b c"]))
    r = gw.complete("be brief", HELLO, budget=budget())
    assert (r.text, r.provider, r.attempts, r.cost_usd) == ("a b c", "fake", 1, 0.0)
    assert r.input_tokens == 4 and r.output_tokens == 3


def test_transient_errors_are_retried_with_growing_backoff():
    fake = FakeProvider([TransientError("HTTP 503"), TransientError("HTTP 429"), "done"])
    gw, sleeps = make(fake, backoff_base_s=1.0)
    r = gw.complete("s", HELLO, budget=budget())
    assert r.text == "done" and r.attempts == 3
    assert 1.0 <= sleeps[0] <= 1.25 and 2.0 <= sleeps[1] <= 2.5


def test_gives_up_after_max_retries():
    gw, sleeps = make(FakeProvider([TransientError("HTTP 500")]), max_retries=2)
    with pytest.raises(LLMError, match="3 tries"):
        gw.complete("s", HELLO, budget=budget())
    assert len(sleeps) == 2


def test_permanent_errors_are_not_retried():
    from backend.llm_gateway.providers import PermanentError

    fake = FakeProvider([PermanentError("HTTP 401")])
    gw, sleeps = make(fake)
    with pytest.raises(LLMError, match="401"):
        gw.complete("s", HELLO, budget=budget())
    assert len(fake.calls) == 1 and sleeps == []


def test_token_cap_refuses_before_calling_the_model():
    fake = FakeProvider()
    gw, _ = make(fake)
    with pytest.raises(BudgetExceeded):
        gw.complete("s", HELLO, budget=budget(tokens=100), max_tokens=500)
    assert fake.calls == []


def test_spend_is_tracked_across_calls_and_stops_at_the_cap():
    # Unknown model: charged the high default price, so the cap trips early.
    class Pricey(FakeProvider):
        model = "some-unlisted-model"

    b = budget(usd=0.0001)
    gw, _ = make(Pricey(["one two three four five six"]))
    gw.complete("s", HELLO, budget=b)
    assert b.used_usd > 0.0001
    with pytest.raises(BudgetExceeded, match="spend cap"):
        gw.complete("s", HELLO, budget=b)


def test_known_prices():
    assert cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == 6.0
    assert cost_usd("llama-3.3-70b-versatile", 10**6, 10**6) == 0.0


def test_log_line_has_counts_but_never_the_prompt_or_answer(caplog):
    caplog.set_level(logging.INFO, logger="trustdesk.llm")
    gw, _ = make(FakeProvider(["SECRET-ANSWER"]))
    gw.complete("SECRET-SYSTEM", [Message("user", "SECRET-QUESTION")], budget=budget())
    line = caplog.text
    assert "llm_call" in line and "in=" in line and "latency_s=" in line
    assert "SECRET" not in line


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_anthropic_request_and_response_shape():
    seen = {}

    def handler(request):
        seen["headers"] = request.headers
        seen["body"] = request.read()
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "hi"}],
                "usage": {"input_tokens": 7, "output_tokens": 2},
            },
        )

    p = AnthropicProvider("k-123", "claude-haiku-5-5", _client(handler))
    out = p.complete("sys", HELLO, 50, 5)
    assert (out.text, out.input_tokens, out.output_tokens) == ("hi", 7, 2)
    assert seen["headers"]["x-api-key"] == "k-123"
    assert b'"system":"sys"' in seen["body"].replace(b" ", b"")


def test_groq_request_and_response_shape():
    def handler(request):
        assert request.headers["authorization"] == "Bearer g-1"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "yo"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 1},
            },
        )

    out = GroqProvider("g-1", "llama-3.3-70b-versatile", _client(handler)).complete(
        "sys", HELLO, 50, 5
    )
    assert (out.text, out.input_tokens, out.output_tokens) == ("yo", 5, 1)


def test_http_failures_map_to_retry_or_stop():
    def status(code):
        p = GroqProvider("k", "m", _client(lambda r: httpx.Response(code)))
        return p.complete("s", HELLO, 5, 5)

    for code in (429, 500, 503):
        with pytest.raises(TransientError):
            status(code)
    with pytest.raises(Exception) as e:
        status(401)
    assert type(e.value).__name__ == "PermanentError"


def test_timeout_is_treated_as_transient():
    def boom(request):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(TransientError):
        GroqProvider("k", "m", _client(boom)).complete("s", HELLO, 5, 5)


def test_default_provider_is_fake_and_needs_no_key():
    gw, b = build_gateway(Settings())
    assert gw.provider.name == "fake" and b.max_usd == 0.25


def test_real_provider_without_a_key_fails_clearly():
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        build_gateway(Settings(llm_provider="anthropic", anthropic_api_key=None))


def test_keys_come_from_the_environment_and_stay_out_of_repr(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-value")
    s = Settings(llm_provider="groq", llm_model="llama-3.3-70b-versatile")
    gw, _ = build_gateway(s)
    assert gw.provider.name == "groq"
    assert "gsk-test-value" not in repr(s)


def test_unknown_provider_is_rejected():
    with pytest.raises(LLMError, match="unknown"):
        build_gateway(Settings(llm_provider="nope"))
