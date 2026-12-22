"""Tests of the RAG code with fake models: no keys, no network, no cost."""

import sqlite3
from types import SimpleNamespace

import pytest
from qdrant_client import QdrantClient

from study_advisor import costs
from study_advisor.rag import by_hand, documents, index, prompt, with_langchain
from study_advisor.rag.documents import Document

SETTINGS = SimpleNamespace(
    embedding_model="text-embedding-3-small",
    chat_model="claude-haiku-5-5",
    anthropic_api_key=SimpleNamespace(get_secret_value=lambda: "test"),
)


def document(name: str, text: str) -> Document:
    metadata = {"type": "subject", "title": name, "code": name, "programmes": [], "url": "u"}
    return Document(id=f"subject/{name}", text=text, metadata=metadata)


def fake_embed(_client, texts):
    """Texts about Python point one way, all others another way."""
    vectors = [[0.0] * index.VECTOR_SIZE for _ in texts]
    for vector, text in zip(vectors, texts, strict=True):
        vector[0 if "Python" in text else 1] = 1.0
    return vectors, 10 * len(texts)


@pytest.fixture
def store(monkeypatch):
    """An in-memory Qdrant and an editable list of documents."""
    client = QdrantClient(":memory:")
    docs = [document("A", "Python a dáta"), document("B", "Účtovníctvo")]
    monkeypatch.setattr(index, "qdrant_client", lambda: client)
    monkeypatch.setattr(index, "openai_client", lambda: None)
    monkeypatch.setattr(index, "embed", fake_embed)
    monkeypatch.setattr(index, "get_settings", lambda: SETTINGS)
    monkeypatch.setattr(index, "load_documents", lambda _path: list(docs))
    return docs


def test_split_keeps_every_line_and_overlaps():
    lines = [f"riadok {n} " + "x" * 90 for n in range(60)]
    chunks = documents.split("\n".join(lines))
    assert len(chunks) > 1
    assert all(len(chunk) <= documents.CHUNK_CHARS for chunk in chunks)
    assert chunks[1].split("\n")[:2] == chunks[0].split("\n")[-2:]
    assert set("\n".join(chunks).split("\n")) == set(lines)


def test_subject_text_puts_facts_first_and_skips_empty_parts():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    subject = db.execute(
        "SELECT 'Etický hacking' name, 'X1' code, NULL goal, 'vie' outcomes, "
        "NULL outline, 'sylabus' syllabus"
    ).fetchone()
    offering = db.execute(
        "SELECT 'HI' programme, 'bakalársky' level, 'denná' form, 'choice' kind, "
        "4 credits, 'summer' semester"
    ).fetchone()
    text = documents.subject_text(subject, [offering])
    assert text.startswith("Predmet: Etický hacking (X1)")
    assert "povinne voliteľný, 4 kreditov, letný semester" in text
    assert "Cieľ" not in text
    assert "Osnova: sylabus" in text


def test_index_pays_only_for_changes(store):
    first = index.build_index()
    assert (first.total, first.embedded, first.removed) == (2, 2, 0)
    assert first.cost == pytest.approx(costs.cost("text-embedding-3-small", 20))
    assert index.build_index().embedded == 0

    store[0] = document("A", "Python, zmenený text")
    del store[1]
    last = index.build_index()
    assert (last.total, last.embedded, last.removed) == (1, 1, 1)


def test_search_returns_nearest_first(store):
    index.build_index()
    sources, _ = by_hand.retrieve("Kde je Python?")
    assert [s.code for s in sources] == ["A", "B"]
    assert sources[0].score > sources[1].score


def fake_anthropic(calls, stop_reason="end_turn"):
    def create(**request):
        calls.append(request)
        return SimpleNamespace(
            stop_reason=stop_reason,
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text="Odpoveď [1]"),
            ],
            usage=SimpleNamespace(input_tokens=1_000_000, output_tokens=1_000_000),
        )

    return lambda **_: SimpleNamespace(messages=SimpleNamespace(create=create))


def test_answer_by_hand(store, monkeypatch):
    index.build_index()
    calls = []
    monkeypatch.setattr(by_hand, "get_settings", lambda: SETTINGS)
    monkeypatch.setattr(by_hand, "Anthropic", fake_anthropic(calls))
    result = by_hand.answer("Kde je Python?")
    assert result.text == "Odpoveď [1]"
    assert result.cost == pytest.approx(0.60, abs=0.001)
    message = calls[0]["messages"][0]["content"]
    assert message.index("Python a dáta") < message.index("Účtovníctvo")
    assert message.endswith("Otázka uchádzača: Kde je Python?")


def test_cut_off_answer_is_an_error(store, monkeypatch):
    index.build_index()
    monkeypatch.setattr(by_hand, "get_settings", lambda: SETTINGS)
    monkeypatch.setattr(by_hand, "Anthropic", fake_anthropic([], stop_reason="max_tokens"))
    with pytest.raises(RuntimeError, match="max_tokens"):
        by_hand.answer("Kde je Python?")


def test_langchain_version_sends_the_same_prompt(monkeypatch):
    source = prompt.Source("A", "A", "u", "Python a dáta", 0.9)
    sent = []

    def invoke(messages):
        sent.extend(messages)
        return SimpleNamespace(
            text="Odpoveď [1]",
            response_metadata={"stop_reason": "end_turn"},
            usage_metadata={"input_tokens": 1_000, "output_tokens": 100},
        )

    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setattr(with_langchain, "get_settings", lambda: SETTINGS)
    monkeypatch.setattr(with_langchain, "retrieve", lambda _question: [source])
    monkeypatch.setattr(with_langchain, "chat_model", lambda: SimpleNamespace(invoke=invoke))
    result = with_langchain.answer("Kde?")
    assert [m.content for m in sent] == [prompt.SYSTEM, prompt.user_message("Kde?", [source])]
    assert result.cost == pytest.approx(0.00015)
