"""Paid-tier prices in USD per 1M tokens, to estimate what a run would cost.

Source: https://aistudio.google.com/docs/pricing (checked 2026-12-11). Prices change; update the date when you re-check.
Thinking tokens are billed as output.
"""

PRICES = {
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
}


def cost_usd(meta: dict) -> float | None:
    """Cost of one request from its saved metadata; None if the model has no price entry or a token count is
    missing (the API can return None for the output count)."""
    price = PRICES.get(meta["model"])
    if price is None or meta.get("input_tokens") is None or meta.get("output_tokens") is None:
        return None
    output = meta["output_tokens"] + (meta.get("thinking_tokens") or 0)
    return (meta["input_tokens"] * price["input"] + output * price["output"]) / 1_000_000
