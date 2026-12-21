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
    ModelBusy,
    ModelOutOfAllowance,
    ModelSetupError,
    RunBudget,
    build_gateway,
)
from backend.llm_gateway.pricing import cost_usd
from backend.llm_gateway.providers import (
    AnthropicProvider,
    GroqProvider,
    PermanentError,
    RateLimited,
    SetupError,
    TransientError,
    XAIProvider,
)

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
    assert type(e.value).__name__ == "SetupError"  # a bad key: a setting, not an outage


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


# --------------------------------------------------------------- xAI (Grok)

GROK = "grok-4.20-0309-non-reasoning"


def _grok_reply(seen):
    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.read()
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "hi from grok"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
            },
        )

    return handler


def test_xai_request_and_response_shape():
    seen = {}
    out = XAIProvider("xai-1", GROK, _client(_grok_reply(seen))).complete("sys", HELLO, 50, 5)
    assert (out.text, out.input_tokens, out.output_tokens) == ("hi from grok", 12, 4)
    assert seen["url"] == "https://api.grok.com/v1/chat/completions"
    assert seen["auth"] == "Bearer xai-1"
    body = seen["body"].replace(b" ", b"")
    assert b'"role":"system","content":"sys"' in body
    assert f'"model":"{GROK}"'.encode() in body


def test_xai_failures_map_to_retry_or_stop():
    for code, error in ((429, TransientError), (503, TransientError), (401, PermanentError)):
        provider = XAIProvider("k", GROK, _client(lambda r, c=code: httpx.Response(c)))
        with pytest.raises(error):
            provider.complete("s", HELLO, 5, 5)


def test_xai_is_picked_from_settings_with_its_own_key_name(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    monkeypatch.setenv("XAI_API_KEY", "xai-test-value")
    s = Settings(llm_provider="xai", llm_model=GROK)
    gw, _ = build_gateway(s)
    assert (gw.provider.name, gw.provider.model) == ("xai", GROK)
    assert "xai-test-value" not in repr(s)


def test_grok_api_key_is_accepted_as_a_second_name(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("GROK_API_KEY", "grok-test-value")
    assert Settings().xai_api_key.get_secret_value() == "grok-test-value"


def test_the_xai_base_url_is_a_setting(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "k")
    gw, _ = build_gateway(
        Settings(llm_provider="xai", llm_model=GROK, xai_base_url="https://api.x.ai/v1/")
    )
    assert gw.provider._url == "https://api.x.ai/v1/chat/completions"


def test_xai_without_a_key_fails_clearly(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    with pytest.raises(LLMError, match="XAI_API_KEY"):
        build_gateway(Settings(llm_provider="xai", llm_model=GROK, _env_file=None))


def test_a_grok_call_is_costed_from_the_checked_price_table():
    assert cost_usd(GROK, 1_000_000, 1_000_000) == pytest.approx(3.75)


def test_the_gateway_retries_a_grok_429_then_succeeds():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429)
        return _grok_reply({})(request)

    gw, sleeps = make(XAIProvider("k", GROK, _client(handler)))
    response = gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert response.text == "hi from grok" and calls["n"] == 2 and len(sleeps) == 1


# --------------------------------------------------------------- rate limits (Groq free tier)


def _groq_429(retry_after=None):
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    return GroqProvider(
        "k", "llama-3.3-70b-versatile", _client(lambda r: httpx.Response(429, headers=headers))
    )


def test_a_429_carries_the_retry_after_hint():
    with pytest.raises(RateLimited) as caught:
        _groq_429("7").complete("s", HELLO, 5, 5)
    assert caught.value.retry_after_s == 7.0
    with pytest.raises(RateLimited) as caught:
        _groq_429("not-a-number").complete("s", HELLO, 5, 5)
    assert caught.value.retry_after_s is None


def test_rate_limits_that_never_clear_end_as_model_busy():
    gw, sleeps = make(_groq_429("1"), max_retries=2)
    with pytest.raises(ModelBusy):
        gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert len(sleeps) == 2 and all(s >= 1.0 for s in sleeps)  # waited at least Retry-After


def test_a_long_retry_after_gives_up_at_once_instead_of_making_someone_wait():
    gw, sleeps = make(_groq_429("45"))
    with pytest.raises(ModelBusy):
        gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert sleeps == []


def test_model_busy_is_still_an_llm_error():
    """Callers that only know LLMError keep working."""
    assert issubclass(ModelBusy, LLMError)


# --------------------------------------------------------------- wrong model or key (HTTP 404)

NOT_FOUND_BODY = {
    "error": {
        "message": "The model `llama-3.3-70b-versatile` does not exist or you do not have access.",
        "type": "invalid_request_error",
        "code": "model_not_found",
    }
}


def test_a_404_is_a_setup_error_with_the_providers_code_and_no_message():
    provider = GroqProvider(
        "gsk-secret",
        "llama-3.3-70b-versatile",
        _client(lambda r: httpx.Response(404, json=NOT_FOUND_BODY)),
    )
    with pytest.raises(SetupError) as caught:
        provider.complete("s", HELLO, 5, 5)
    assert str(caught.value) == "HTTP 404 model_not_found"


def test_a_setup_error_is_not_retried_and_the_log_line_names_the_code(caplog):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(404, json=NOT_FOUND_BODY)

    gw, sleeps = make(GroqProvider("gsk-secret", "llama-3.3-70b-versatile", _client(handler)))
    with caplog.at_level(logging.WARNING, logger="trustdesk.llm"):
        with pytest.raises(ModelSetupError):
            gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert calls["n"] == 1 and sleeps == []
    assert "model_not_found" in caplog.text
    assert "gsk-secret" not in caplog.text and "does not exist" not in caplog.text


def test_an_odd_error_body_is_ignored_safely():
    for body in (b"not json", b'{"error": "a string"}', b'{"error": {"code": "has spaces <x>"}}'):
        provider = GroqProvider("k", "m", _client(lambda r, b=body: httpx.Response(404, content=b)))
        with pytest.raises(SetupError) as caught:
            provider.complete("s", HELLO, 5, 5)
        assert str(caught.value) == "HTTP 404"


def test_gpt_oss_on_groq_gets_short_hidden_reasoning_and_token_headroom():
    seen = {}

    def handler(request):
        seen["body"] = request.read()
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"route": "data"}'}}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 90},
            },
        )

    out = GroqProvider("k", "openai/gpt-oss-20b", _client(handler)).complete("s", HELLO, 50, 5)
    body = seen["body"].replace(b" ", b"")
    assert b'"max_tokens":434' in body
    assert b'"reasoning_effort":"low"' in body and b'"include_reasoning":false' in body
    assert out.text == '{"route": "data"}'


def test_other_groq_models_get_no_reasoning_fields():
    seen = {}

    def handler(request):
        seen["body"] = request.read()
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "x"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            },
        )

    GroqProvider("k", "qwen/qwen3.8-27b", _client(handler)).complete("s", HELLO, 50, 5)
    assert b"reasoning" not in seen["body"] and b'"max_tokens":50' in seen["body"].replace(
        b" ", b""
    )


# --------------------------------------------------------------- which allowance ran out


def _limited(headers):
    body = {"error": {"code": "rate_limit_exceeded", "message": "Limit reached for org abc"}}
    return GroqProvider(
        "gsk-secret",
        "openai/gpt-oss-20b",
        _client(lambda r: httpx.Response(429, headers=headers, json=body)),
    )


def test_a_429_names_the_code_and_the_remaining_allowance():
    headers = {
        "retry-after": "7",
        "x-ratelimit-remaining-requests": "0",
        "x-ratelimit-reset-requests": "2h30m",
    }
    with pytest.raises(RateLimited) as caught:
        _limited(headers).complete("s", HELLO, 5, 5)
    error = caught.value
    assert error.code == "rate_limit_exceeded" and error.daily_allowance_used
    assert str(error) == (
        "HTTP 429 rate_limit_exceeded requests_left=0 requests_reset=2h30m retry_after=7s"
    )


def test_a_spent_daily_allowance_fails_at_once_with_its_own_error(caplog):
    gw, sleeps = make(_limited({"retry-after": "5", "x-ratelimit-remaining-requests": "0"}))
    with caplog.at_level(logging.WARNING, logger="trustdesk.llm"):
        with pytest.raises(ModelOutOfAllowance):
            gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert sleeps == []
    assert "requests_left=0" in caplog.text and "gsk-secret" not in caplog.text
    assert "org abc" not in caplog.text


def test_a_retry_after_over_a_minute_is_treated_as_an_allowance_not_a_blip():
    gw, sleeps = make(_limited({"retry-after": "3600"}))
    with pytest.raises(ModelOutOfAllowance):
        gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert sleeps == []


def test_a_per_minute_limit_is_waited_out_then_answered():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                429, headers={"retry-after": "12", "x-ratelimit-remaining-tokens": "0"}
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            },
        )

    gw, sleeps = make(GroqProvider("k", "openai/gpt-oss-20b", _client(handler)))
    assert gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20).text == "ok"
    assert sleeps == [12.0]


def test_waiting_stops_once_the_total_wait_would_pass_thirty_seconds():
    gw, sleeps = make(_limited({"retry-after": "18"}), max_retries=5)
    with pytest.raises(ModelBusy) as caught:
        gw.complete("sys", HELLO, budget=RunBudget(10_000, 1.0), max_tokens=20)
    assert not isinstance(caught.value, ModelOutOfAllowance)
    assert sleeps == [18.0]
