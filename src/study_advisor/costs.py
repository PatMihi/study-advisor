"""Prices in dollars per million tokens, checked on 2026-12-22."""

PRICES = {  # model: (input, output)
    "text-embedding-3-small": (0.02, 0.0),
    "text-embedding-3-large": (0.13, 0.0),
    "claude-haiku-5-5": (0.10, 0.50),  # for prompts up to 100,000 tokens
    "claude-sonnet-5-6": (2.00, 10.00),
}


def cost(model: str, input_tokens: int, output_tokens: int = 0) -> float:
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
