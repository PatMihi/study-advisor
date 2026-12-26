"""Jev by TypeSafe: a small model that only chooses between given options.

It costs about a hundredth of Claude Sonnet and says how sure it is, but gives no reason. The API
is one simple request, so no extra package is needed: https://docs.typesafe.ai/api
"""

from functools import lru_cache

import httpx

from study_advisor import costs
from study_advisor.settings import get_settings

MODEL = "jev-1.16.0"  # a fixed version, so that runs stay comparable
RETRIES = 3  # when the connection fails


@lru_cache
def _client() -> httpx.Client:
    key = get_settings().typesafe_api_key.get_secret_value()
    return httpx.Client(
        base_url="https://api.typesafe.ai",
        headers={"Authorization": f"Bearer {key}"},
        timeout=30,
        transport=httpx.HTTPTransport(retries=RETRIES),
    )


def choose(state: dict[str, str], instructions: str, options: dict[str, str]):
    """Return the chosen option, how sure Jev is (0 to 1) and the cost."""
    question = {"type": "choice", "instructions": instructions, "criteria": options}
    response = _client().post(
        "/v1/systemone", json={"model": MODEL, "state": state, "questions": {"q": question}}
    )
    response.raise_for_status()
    body = response.json()
    answer = body["answers"]["q"]
    return answer["choice"], answer["confidence"], costs.cost(MODEL, body["usage"]["input_tokens"])


def score(state: dict[str, str], instructions: dict[str, str], levels: list[str]):
    """Rate one text by several named questions. Return the ratings (0 = first level) and cost."""
    questions = {
        name: {"type": "score", "instructions": text, "criteria": levels}
        for name, text in instructions.items()
    }
    response = _client().post(
        "/v1/systemone", json={"model": MODEL, "state": state, "questions": questions}
    )
    response.raise_for_status()
    body = response.json()
    ratings = {name: answer["score"] for name, answer in body["answers"].items()}
    return ratings, costs.cost(MODEL, body["usage"]["input_tokens"])
