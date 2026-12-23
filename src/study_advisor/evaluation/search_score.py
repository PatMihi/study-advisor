"""Score the search. This is plain arithmetic: no LLM, no cost, the same result every time."""

from collections.abc import Sequence

from study_advisor.evaluation.questions import Question


def _matches(document_id: str, wanted: str) -> bool:
    """`bHI_22/admission` matches every piece of that text, `programme/bHI_22/admission/2`."""
    key = document_id.split("/", 1)[1]
    return key == wanted or key.startswith(f"{wanted}/")


def found(question: Question, document_ids: Sequence[str]) -> float | None:
    """Share of the needs that the search satisfied (recall). None if nothing is expected."""
    if not question.relevant:
        return None
    satisfied = [
        any(_matches(document, wanted) for document in document_ids for wanted in need)
        for need in question.relevant
    ]
    return sum(satisfied) / len(satisfied)


def first_rank(question: Question, document_ids: Sequence[str]) -> int | None:
    """Position of the first useful document, starting at 1. None if there is none."""
    wanted = [item for need in question.relevant for item in need]
    for rank, document in enumerate(document_ids, start=1):
        if any(_matches(document, item) for item in wanted):
            return rank
    return None
