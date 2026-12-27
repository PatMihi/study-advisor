"""A daily limit on what the web page may spend, for all visitors together.

The sum is kept in memory, so it starts from zero when the app restarts. The limits set at Anthropic
and OpenAI are therefore the final protection; this one makes sure that one busy day cannot use up
everything.
"""

from datetime import UTC, date, datetime
from threading import Lock

UNKNOWN = 0.01  # counted for an answer that failed, because its real cost is not known

_lock = Lock()
_day: date | None = None
_spent = 0.0


def spent() -> float:
    """Dollars spent today."""
    global _day, _spent
    with _lock:
        today = datetime.now(UTC).date()
        if today != _day:
            _day, _spent = today, 0.0
        return _spent


def add(cost: float) -> None:
    global _spent
    spent()  # starts a new day when needed
    with _lock:
        _spent += cost
