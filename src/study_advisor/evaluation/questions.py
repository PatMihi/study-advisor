"""Read the test questions from evals/questions.toml."""

import tomllib
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from study_advisor import config

PATH = config.ROOT / "evals" / "questions.toml"


class Question(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")  # a misspelt field is an error

    id: str
    question: str
    expected: str
    before: list[str] = []  # earlier messages of the same conversation
    relevant: list[list[str]] = []
    sql: str | None = None
    result: list[list[int | str]] | None = None

    @property
    def group(self) -> str:
        return self.id.split("-")[0]


def load(prefixes: Sequence[str] = ("",)) -> list[Question]:
    rows = tomllib.loads(PATH.read_text(encoding="utf-8"))["question"]
    questions = [Question(**row) for row in rows]
    if len({q.id for q in questions}) != len(questions):
        raise ValueError("Question ids must be unique")
    return [q for q in questions if q.id.startswith(tuple(prefixes))]
