"""RAG without a framework, so that every step is visible.

1. Embed the question.          2. Find the nearest documents, not too similar.
3. Put them into a prompt.      4. Let the LLM answer from them.
"""

from functools import lru_cache

from anthropic import Anthropic

from study_advisor import costs
from study_advisor.rag import index
from study_advisor.rag.prompt import (
    CANDIDATES,
    EFFORT,
    MAX_TOKENS,
    SYSTEM,
    TOP_K,
    Answer,
    Source,
    user_message,
    varied,
)
from study_advisor.settings import get_settings


def retrieve(question: str, limit: int = TOP_K) -> tuple[list[Source], int]:
    """Steps 1 and 2. The score is cosine similarity: closer to 1 means closer in meaning."""
    [vector], tokens = index.embed(index.openai_client(), [question])
    found = index.qdrant_client().query_points(index.COLLECTION, query=vector, limit=CANDIDATES)
    sources = [
        Source(
            id=point.payload["metadata"]["id"],
            title=point.payload["metadata"]["title"],
            code=point.payload["metadata"]["code"],
            url=point.payload["metadata"]["url"],
            text=point.payload["page_content"],
            score=point.score,
        )
        for point in found.points
    ]
    return varied(sources, limit), tokens


@lru_cache
def anthropic_client() -> Anthropic:
    return Anthropic(api_key=get_settings().anthropic_api_key.get_secret_value())


def answer(question: str) -> Answer:
    settings = get_settings()
    sources, question_tokens = retrieve(question)

    response = anthropic_client().messages.create(
        model=settings.chat_model,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        output_config={"effort": EFFORT},
        messages=[{"role": "user", "content": user_message(question, sources)}],
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"The answer is incomplete: {response.stop_reason}")

    usage = response.usage
    return Answer(
        text="".join(block.text for block in response.content if block.type == "text"),
        sources=sources,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost=costs.cost(settings.embedding_model, question_tokens)
        + costs.cost(settings.chat_model, usage.input_tokens, usage.output_tokens),
    )
