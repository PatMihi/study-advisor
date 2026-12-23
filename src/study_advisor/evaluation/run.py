"""Ask all test questions, score them, save the result and compare it with an earlier run."""

import json
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from study_advisor import config
from study_advisor.evaluation import jev, judge, search_score
from study_advisor.evaluation.questions import Question
from study_advisor.rag.prompt import FAILED, Answer
from study_advisor.settings import get_settings

RESULTS = config.ROOT / "evals" / "results"
VERDICTS = ["correct", "partial", "declined", "wrong"]
WORKERS = 12


def score_search(question: Question, document_ids: list[str]) -> dict:
    return {
        "id": question.id,
        "documents": document_ids,
        "found": search_score.found(question, document_ids),
        "first_rank": search_score.first_rank(question, document_ids),
    }


def run_search(questions: list[Question], retrieve: Callable) -> list[dict]:
    with ThreadPoolExecutor(WORKERS) as pool:
        found = pool.map(lambda q: [source.id for source in retrieve(q.question)[0]], questions)
        return [score_search(q, ids) for q, ids in zip(questions, found, strict=True)]


def score_answer(question: Question, answer: Answer) -> dict:
    correctness, cost_1 = judge.correctness(question, answer.text)
    grounding, cost_2 = judge.grounding(question, answer)
    return {
        **score_search(question, [source.id for source in answer.sources]),
        "tools": answer.tools,
        "answer": answer.text,
        "verdict": correctness.verdict,
        "reason": correctness.reason,
        "unsupported_claims": grounding.unsupported_claims,
        "answer_cost": answer.cost,
        "cost": answer.cost + cost_1 + cost_2,
    }


def run(
    questions: list[Question], ask: Callable[[Question], Answer], note: str, about: dict
) -> dict:
    """An error stops the run: a result with missing questions could not be compared.

    `about` describes the tested version, for example its instructions.
    """
    settings = get_settings()
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(lambda q: score_answer(q, ask(q)), questions))
    return {
        "created": datetime.now().isoformat(timespec="seconds"),
        "note": note,
        "settings": {
            "chat_model": settings.chat_model,
            "judge_model": f"{jev.MODEL}, {settings.strong_judge_model} when not sure"
            if settings.typesafe_api_key
            else settings.strong_judge_model,
            "embedding_model": settings.embedding_model,
            **about,
        },
        "rows": rows,
    }


def save(result: dict) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{result['created'].replace(':', '')}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def latest() -> dict | None:
    """The newest saved run."""
    paths = sorted(RESULTS.glob("*.json"))
    return json.loads(paths[-1].read_text(encoding="utf-8")) if paths else None


def search_summary(rows: list[dict]) -> str:
    scored = [row for row in rows if row["found"] is not None]
    if not scored:
        return "Search: no questions with known documents"
    recall = sum(row["found"] for row in scored) / len(scored)
    reciprocal = sum(1 / row["first_rank"] if row["first_rank"] else 0 for row in scored)
    return (
        f"Search ({len(scored)} questions): found {recall:.0%} of what was needed, "
        f"rank score {reciprocal / len(scored):.2f} (1.00 = always first)"
    )


def summary(result: dict) -> str:
    rows = result["rows"]
    lines = [f"{'group':<10}" + "".join(f"{v:>10}" for v in VERDICTS) + f"{'to check':>10}"]
    for group in [*dict.fromkeys(_group(row) for row in rows), "all"]:
        members = [row for row in rows if group in ("all", _group(row))]
        counts = Counter(row["verdict"] for row in members)
        invented = sum(bool(row["unsupported_claims"]) for row in members)
        lines.append(f"{group:<10}" + "".join(f"{counts[v]:>10}" for v in VERDICTS))
        lines[-1] += f"{invented:>10}"
    lines += ["", search_summary(rows), f"Cost: ${sum(row['cost'] for row in rows):.3f}"]
    calls = [call for row in rows for call in row.get("tools", [])]
    if failed := [call for call in calls if call.endswith(FAILED)]:
        lines.append(f"WARNING: {len(failed)} of {len(calls)} tool calls failed: {failed[0]}")
    return "\n".join(lines)


def _group(row: dict) -> str:
    return row["id"].split("-")[0]


def changes(old: dict, new: dict) -> list[str]:
    """Questions whose verdict differs. Questions missing from either run are left out."""
    before = {row["id"]: row["verdict"] for row in old["rows"]}
    return [
        f"{row['id']}: {before[row['id']]} -> {row['verdict']}"
        for row in new["rows"]
        if row["id"] in before and before[row["id"]] != row["verdict"]
    ]
