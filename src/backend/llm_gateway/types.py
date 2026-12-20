"""Plain data shapes shared by the gateway and its providers."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    role: str  # "user" or "assistant"
    content: str


@dataclass(frozen=True)
class ProviderResult:
    """What a provider hands back, before the gateway adds cost and timing."""

    text: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_s: float
    attempts: int
