"""Show a finished run in LangSmith, where runs can be compared side by side.

Nothing is asked or judged again: LangSmith receives the answers and scores we already have. The
JSON files in evals/results stay the main record.
"""

import hashlib

from langsmith import Client

from study_advisor.evaluation.questions import Question
from study_advisor.settings import get_settings


def dataset_name(questions: list[Question]) -> str:
    """Changed questions get a new dataset, so only runs with the same questions are compared."""
    content = "".join(q.model_dump_json(include={"id", "question", "expected"}) for q in questions)
    return f"study-advisor-{hashlib.sha256(content.encode()).hexdigest()[:8]}"


def upload(questions: list[Question], result: dict) -> str:
    settings = get_settings()
    if not settings.langsmith_api_key:
        raise RuntimeError("LANGSMITH_API_KEY is not set")
    client = Client(
        api_url=settings.langsmith_endpoint,
        api_key=settings.langsmith_api_key.get_secret_value(),
    )
    name = dataset_name(questions)
    if not client.has_dataset(dataset_name=name):
        dataset = client.create_dataset(name)
        examples = [
            {
                "inputs": {"id": q.id, "question": q.question},
                "outputs": {"expected": q.expected},
                "metadata": {"group": q.group},
            }
            for q in questions
        ]
        client.create_examples(dataset_id=dataset.id, examples=examples)

    rows = {row["id"]: row for row in result["rows"]}

    def saved_answer(inputs: dict) -> dict:
        return {"answer": rows[inputs["id"]]["answer"]}

    def saved_scores(inputs: dict) -> list[dict]:
        row = rows[inputs["id"]]
        scores = [
            {"key": "correct", "score": row["verdict"] == "correct", "comment": row["reason"]},
            {"key": "verdict", "value": row["verdict"]},
        ]
        if row["found"] is not None:
            scores.append({"key": "found", "score": row["found"]})
        return scores

    experiment = client.evaluate(
        saved_answer,
        data=name,
        evaluators=[saved_scores],
        experiment_prefix=result["note"] or "run",
        metadata={k: v for k, v in result["settings"].items() if k != "system_prompt"},
        max_concurrency=4,
        disable_evaluator_tracing=True,
    )
    return f"{name} / {experiment.experiment_name}"
