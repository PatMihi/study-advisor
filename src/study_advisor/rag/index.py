"""Embed the documents and store them in Qdrant.

An embedding turns a text into a long list of numbers. Texts with similar meaning get similar
numbers, which is what makes search by meaning possible.
"""

import hashlib
import uuid
from dataclasses import dataclass
from functools import lru_cache

from openai import OpenAI
from qdrant_client import QdrantClient, models

from study_advisor import config, costs, online
from study_advisor.rag.documents import Document, fingerprint_source, load_documents
from study_advisor.settings import get_settings

COLLECTION = "fhi"
VECTOR_SIZES = {"text-embedding-3-small": 1536, "text-embedding-3-large": 3072}
BATCH = 64


@dataclass(frozen=True)
class IndexResult:
    total: int
    embedded: int
    removed: int
    cost: float


@lru_cache  # one shared connection; opening a new one for each question is slow
def openai_client() -> OpenAI:
    return OpenAI(api_key=get_settings().openai_api_key.get_secret_value())


@lru_cache
def qdrant_client() -> QdrantClient:
    """The server has no Docker. There, Qdrant's library reads the vectors from files itself."""
    if online.settings().data_token:
        # The page answers each visitor in another thread, and all of them share this client.
        return QdrantClient(path=str(config.VECTORS), force_disable_check_same_thread=True)
    return QdrantClient(url=get_settings().qdrant_url)


def embed(client: OpenAI, texts: list[str]) -> tuple[list[list[float]], int]:
    """Return one vector per text, and the number of tokens paid for."""
    response = client.embeddings.create(model=get_settings().embedding_model, input=texts)
    return [item.embedding for item in response.data], response.usage.total_tokens


def point_id(document_id: str) -> str:
    """Qdrant needs a UUID. The same document always gets the same one."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, document_id))


def build_index() -> IndexResult:
    """Bring Qdrant up to date, paying only for documents that are new or changed."""
    model = get_settings().embedding_model
    documents = load_documents(config.DB_PATH)
    qdrant, openai = qdrant_client(), openai_client()
    _prepare_collection(qdrant, VECTOR_SIZES[model])

    stored, _ = qdrant.scroll(COLLECTION, limit=10_000, with_payload=["fingerprint"])
    old = {str(point.id): point.payload["fingerprint"] for point in stored}
    new = {
        point_id(d.id): hashlib.sha256(fingerprint_source(d, model).encode()).hexdigest()
        for d in documents
    }
    changed = [d for d in documents if old.get(point_id(d.id)) != new[point_id(d.id)]]

    tokens = 0
    for start in range(0, len(changed), BATCH):
        batch = changed[start : start + BATCH]
        vectors, used = embed(openai, [d.text for d in batch])
        tokens += used
        qdrant.upsert(
            COLLECTION,
            [_point(d, vector, new) for d, vector in zip(batch, vectors, strict=True)],
        )

    stale = list(old.keys() - new.keys())
    if stale:
        qdrant.delete(COLLECTION, models.PointIdsList(points=stale))
    return IndexResult(len(documents), len(changed), len(stale), costs.cost(model, tokens))


def _prepare_collection(qdrant: QdrantClient, size: int) -> None:
    """A collection holds vectors of one size, so another embedding model may need a new one."""
    if qdrant.collection_exists(COLLECTION):
        if qdrant.get_collection(COLLECTION).config.params.vectors.size == size:
            return
        qdrant.delete_collection(COLLECTION)
    qdrant.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(size=size, distance=models.Distance.COSINE),
    )


def _point(document: Document, vector: list[float], fingerprints: dict[str, str]):
    key = point_id(document.id)
    # "page_content" and "metadata" are the names LangChain expects, so both versions can share
    # one index.
    payload = {
        "page_content": document.text,
        "metadata": {**document.metadata, "id": document.id},
        "fingerprint": fingerprints[key],
    }
    return models.PointStruct(id=key, vector=vector, payload=payload)
