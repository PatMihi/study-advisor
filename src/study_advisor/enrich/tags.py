"""Score all subjects, and check the models against a person's scores.

The scores are kept in a file in git, not only in the database: the database is rebuilt from
scratch each time, and that should stay free and always give the same result.
"""

import csv
import json
import sqlite3
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from study_advisor import config
from study_advisor.enrich.topics import TOPICS, is_lesson, subject_text, text_id

SCORER = "jev"  # closer to the person's scores than Claude Haiku, see docs/07-topics.md
IMPORTANT = 1.5  # from here on, a topic is an important part of a subject (2 after rounding)
MAIN = 2.5
WORKERS = 8

Scores = dict[str, float]


def load() -> dict[str, dict]:
    if not config.TOPIC_SCORES.exists():
        return {}
    return json.loads(config.TOPIC_SCORES.read_text(encoding="utf-8"))


def outdated(subject: Mapping, saved: dict[str, dict]) -> bool:
    """True when a subject that can be scored has no scores for its current text."""
    if not is_lesson(subject):
        return False
    return saved.get(subject["code"], {}).get("text") != text_id(subject_text(subject))


def _subjects() -> list[sqlite3.Row]:
    with closing(sqlite3.connect(config.DB_PATH)) as db:
        db.row_factory = sqlite3.Row
        return db.execute("SELECT * FROM subject ORDER BY code").fetchall()


def _score(texts: list[str], scorer: str) -> tuple[list[Scores], float]:
    from study_advisor.enrich.scorers import SCORERS  # needs API keys, building does not

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(SCORERS[scorer], texts))
    return [scores for scores, _ in results], sum(cost for _, cost in results)


def update() -> tuple[int, float]:
    """Score new and changed subjects. Return how many texts were scored and the cost."""
    saved, subjects = load(), _subjects()
    # Versions of a subject often have the same text, so they get the same scores.
    todo = {text_id(t): t for s in subjects if outdated(s, saved) for t in [subject_text(s)]}
    results, cost = _score(list(todo.values()), SCORER)
    fresh = dict(zip(todo, results, strict=True))

    lines = []
    for subject in filter(is_lesson, subjects):
        text = text_id(subject_text(subject))
        scores = fresh.get(text) or saved[subject["code"]]["scores"]
        rounded = {topic: round(score, 2) for topic, score in scores.items()}
        entry = {"name": subject["name"], "text": text, "scores": rounded}
        lines.append(f"{json.dumps(subject['code'])}: {json.dumps(entry, ensure_ascii=False)}")
    config.TOPIC_SCORES.write_text(
        "{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n"
    )
    return len(todo), cost


def _person() -> dict[str, Scores]:
    with config.PERSON_SCORES.open(encoding="utf-8", newline="") as file:
        return {
            row["code"]: {topic: float(row[topic] or 0) for topic in TOPICS}
            for row in csv.DictReader(file)
        }


def agreement(person: dict[str, Scores], model: dict[str, Scores]) -> dict[str, float]:
    """How well a model agrees with a person, over all subjects and topics.

    Most scores are 0, so plain agreement would look good even for a model that always says 0.
    `f1` therefore looks only at the topics that one of them finds important.
    """
    pairs = [(person[code][topic], model[code][topic]) for code in person for topic in TOPICS]
    both = sum(a >= IMPORTANT and b >= IMPORTANT for a, b in pairs)
    one = sum((a >= IMPORTANT) != (b >= IMPORTANT) for a, b in pairs)
    return {
        "f1": 2 * both / (2 * both + one),
        "same": sum(a == round(b) for a, b in pairs) / len(pairs),
        "far": sum(abs(a - round(b)) >= 2 for a, b in pairs),
    }


def check(scorer: str) -> tuple[dict[str, float], float]:
    person = _person()
    texts = {s["code"]: subject_text(s) for s in _subjects() if s["code"] in person}
    results, cost = _score(list(texts.values()), scorer)
    return agreement(person, dict(zip(texts, results, strict=True))), cost
