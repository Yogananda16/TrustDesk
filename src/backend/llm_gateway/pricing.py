"""Price per million tokens (input, output) in US dollars.

These numbers are for the spend cap and the cost log, not for billing. Check
them against the provider's pricing page before relying on them, and edit this
table when prices change. A model that is not listed is charged at
DEFAULT_PRICE, which is deliberately high: a forgotten entry makes the cap
trip early instead of letting spend run past it.
"""

PRICE_PER_MILLION: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (1.0, 5.0),
    "claude-sonnet-5-5": (3.0, 15.0),
    "claude-opus-5-5": (15.0, 75.0),
    # Groq's free tier costs nothing; it is rate-limited instead.
    "llama-3.3-70b-versatile": (0.0, 0.0),
    "llama-3.1-8b-instant": (0.0, 0.0),
    "fake-model": (0.0, 0.0),
}

DEFAULT_PRICE = (15.0, 75.0)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICE_PER_MILLION.get(model, DEFAULT_PRICE)
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
