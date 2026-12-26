"""The same RAG built from LangChain parts. Compare it step by step with by_hand.py.

LangChain replaces the provider-specific calls with common interfaces, so changing the model or
the vector store is a small edit. It also records every step in LangSmith.
"""

from functools import lru_cache

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from langsmith import traceable
from qdrant_client.models import FieldCondition, Filter, MatchValue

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


@lru_cache
def vector_store() -> QdrantVectorStore:
    settings = get_settings()
    embeddings = OpenAIEmbeddings(model=settings.embedding_model, api_key=settings.openai_api_key)
    return QdrantVectorStore(index.qdrant_client(), index.COLLECTION, embeddings)


@lru_cache
def chat_model() -> ChatAnthropic:
    settings = get_settings()
    return ChatAnthropic(
        model=settings.chat_model,
        api_key=settings.anthropic_api_key,
        max_tokens=MAX_TOKENS,
        effort=EFFORT,
    )


@traceable(run_type="retriever")
def retrieve(question: str, limit: int = TOP_K, level: str | None = None) -> list[Source]:
    """`level` leaves out texts about other levels of study before the search, not after it."""
    only = None
    if level:
        condition = FieldCondition(key="metadata.levels", match=MatchValue(value=level))
        only = Filter(must=[condition])
    sources = [
        Source(
            id=document.metadata["id"],
            title=document.metadata["title"],
            code=document.metadata["code"],
            url=document.metadata["url"],
            text=document.page_content,
            score=score,
        )
        for document, score in vector_store().similarity_search_with_score(
            question, k=CANDIDATES, filter=only
        )
    ]
    return varied(sources, limit)


@traceable(name="basic-rag")
def answer(question: str) -> Answer:
    sources = retrieve(question)
    response = chat_model().invoke(
        [SystemMessage(SYSTEM), HumanMessage(user_message(question, sources))]
    )
    if (reason := response.response_metadata.get("stop_reason")) != "end_turn":
        raise RuntimeError(f"The answer is incomplete: {reason}")

    usage = response.usage_metadata
    return Answer(
        text=response.text,
        sources=sources,
        input_tokens=usage["input_tokens"],
        output_tokens=usage["output_tokens"],
        # LangChain does not report tokens for embedding the question; they cost next to nothing.
        cost=costs.cost(get_settings().chat_model, usage["input_tokens"], usage["output_tokens"]),
    )
