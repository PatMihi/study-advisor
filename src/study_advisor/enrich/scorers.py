"""Two ways to score one subject for all topics: Jev and Claude Haiku. Both return 0 to 3."""

import json
from collections.abc import Callable

from study_advisor import costs
from study_advisor.enrich.topics import LEVELS, TOPICS
from study_advisor.evaluation import jev
from study_advisor.rag.by_hand import anthropic_client
from study_advisor.settings import get_settings

Scorer = Callable[[str], tuple[dict[str, float], float]]  # text -> scores by topic, cost
MAX_TOKENS = 4000

TASK = f"""\
You get the description of one university subject, mostly in Slovak. For each topic, score how much
the subject is about it:

{"\n".join(f"{number} = {level}" for number, level in enumerate(LEVELS))}

Topics:
{"\n".join(f"- {key}: {meaning}" for key, meaning in TOPICS.values())}

Score every topic on its own: a subject can have several main topics, or none, and most topics get
0. Judge by the content, not only by the name."""

SCHEMA = {
    "type": "object",
    "properties": {key: {"type": "integer", "enum": [0, 1, 2, 3]} for key, _ in TOPICS.values()},
    "required": [key for key, _ in TOPICS.values()],
    "additionalProperties": False,
}


def by_jev(text: str) -> tuple[dict[str, float], float]:
    """One request with one question per topic. A score such as 1.7 means "between 1 and 2"."""
    instructions = {
        topic: f"How much is this university subject about the topic? {meaning}"
        for topic, (_, meaning) in TOPICS.items()
    }
    return jev.score({"subject": text}, instructions, LEVELS)


def by_claude(text: str) -> tuple[dict[str, float], float]:
    model = get_settings().chat_model
    response = anthropic_client().messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=TASK,
        messages=[{"role": "user", "content": text}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"Claude did not finish: {response.stop_reason}")
    scores = json.loads(next(block.text for block in response.content if block.type == "text"))
    usage = response.usage
    return (
        {topic: float(scores[key]) for topic, (key, _) in TOPICS.items()},
        costs.cost(model, usage.input_tokens, usage.output_tokens),
    )


SCORERS: dict[str, Scorer] = {"jev": by_jev, "claude": by_claude}
