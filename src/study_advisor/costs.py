"""Prices in dollars per million tokens, checked on 2026-12-22."""

PRICES = {  # model: (input, output)
    "text-embedding-3-small": (0.02, 0.0),
    "text-embedding-3-large": (0.13, 0.0),
    "claude-haiku-5-5": (0.10, 0.50),  # for prompts up to 100,000 tokens
    "claude-sonnet-5-6": (2.00, 10.00),
    "jev-1.16.0": (0.042, 0.0),  # half price until 2026-12-31
}
CACHE_READ, CACHE_WRITE = 0.1, 1.25  # share of the input price, for Claude Haiku


def cost(
    model: str,
    input_tokens: int,
    output_tokens: int = 0,
    cache_read: int = 0,
    cache_write: int = 0,
) -> float:
    """`input_tokens` is the total. The cached parts of it have their own prices (Anthropic)."""
    price_in, price_out = PRICES[model]
    full_price = input_tokens - cache_read - cache_write
    weighted = full_price + CACHE_READ * cache_read + CACHE_WRITE * cache_write
    return (weighted * price_in + output_tokens * price_out) / 1_000_000
