"""Tests of the evaluation itself: no paid calls. Wrong tests would mislead every later decision."""

import json
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

from study_advisor import config
from study_advisor.evaluation import judge, run, search_score
from study_advisor.evaluation.questions import Question, load
from study_advisor.rag.documents import load_documents
from study_advisor.rag.prompt import Answer, Source


def question(relevant=(), name="topic-x") -> Question:
    return Question(id=name, question="?", expected="!", relevant=list(relevant))


def test_found_counts_needs_not_documents():
    q = question([["A1", "A2"], ["B1"]])
    assert search_score.found(q, ["subject/A1", "subject/A2"]) == 0.5
    assert search_score.found(q, ["subject/A2", "subject/B1"]) == 1
    assert search_score.found(question(), ["subject/A1"]) is None


def test_programme_sections_match_all_their_pieces_and_nothing_else():
    q = question([["bHI_22/admission"]])
    ids = ["programme/bHI_22/graduate/1", "programme/bHI_22/admission/3"]
    assert search_score.first_rank(q, ids) == 2
    assert search_score.first_rank(q, ids[:1]) is None


def test_similar_codes_are_not_confused():
    assert search_score.found(question([["IIE21001"]]), ["subject/IIE210012"]) == 0


def row(name, verdict, found=None, rank=None, claims=()):
    return {
        "id": name,
        "verdict": verdict,
        "found": found,
        "first_rank": rank,
        "unsupported_claims": list(claims),
        "cost": 0.01,
    }


def test_summary_and_changes():
    old = {"rows": [row("fact-a", "correct"), row("db-b", "wrong")]}
    new = {
        "rows": [
            row("fact-a", "correct", found=1, rank=2),
            row("db-b", "partial", claims=["x"]),
            row("db-new", "wrong"),
        ]
    }
    text = run.summary(new)
    assert text.splitlines()[-4].split() == ["all", "1", "1", "0", "1", "1"]
    assert "rank score 0.50" in text
    assert run.changes(old, new) == ["db-b: wrong -> partial"]


def test_run_saves_a_readable_result(monkeypatch, tmp_path):
    asked = []

    def parse(**request):
        asked.append(request["model"])
        if request["output_format"] is judge.Correctness:
            output = judge.Correctness(reason="ok", verdict="correct")
        else:
            output = judge.Grounding(unsupported_claims=[])
        usage = SimpleNamespace(input_tokens=0, output_tokens=0)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=output, usage=usage)

    settings = SimpleNamespace(
        chat_model="chat",
        typesafe_api_key=None,
        embedding_model="embedding",
        judge_model="claude-haiku-5-5",
        strong_judge_model="claude-sonnet-5-6",
    )
    fake = SimpleNamespace(messages=SimpleNamespace(parse=parse))
    monkeypatch.setattr(judge, "anthropic_client", lambda: fake)
    monkeypatch.setattr(judge, "get_settings", lambda: settings)
    monkeypatch.setattr(run, "get_settings", lambda: settings)
    monkeypatch.setattr(run, "RESULTS", tmp_path)

    source = Source("subject/A1", "Účtovníctvo", "A1", "u", "text", 0.5)
    answer = Answer("Odpoveď", [source], 1, 1, 0.5)
    result = run.run([question([["A1"]])], lambda _: answer, "poznámka", {"engine": "x"})
    run.save(result)

    assert sorted(asked) == ["claude-haiku-5-5", "claude-sonnet-5-6"]
    assert run.latest() == result
    assert result["rows"][0]["found"] == 1
    assert result["rows"][0]["cost"] == 0.5


@pytest.mark.parametrize(("confidence", "asks_sonnet"), [(0.95, False), (0.6, True)])
def test_sonnet_decides_only_when_jev_is_not_sure(monkeypatch, confidence, asks_sonnet):
    sonnet = judge.Correctness(reason="lebo", verdict="wrong")
    settings = SimpleNamespace(typesafe_api_key="key", strong_judge_model="sonnet")
    monkeypatch.setattr(judge, "get_settings", lambda: settings)
    monkeypatch.setattr(judge.jev, "choose", lambda *_: ("correct", confidence, 0.001))
    monkeypatch.setattr(judge, "_ask", lambda *_: (sonnet, 0.01))

    result, cost = judge.correctness(question(), "Odpoveď")
    assert result.verdict == ("wrong" if asks_sonnet else "correct")
    assert cost == pytest.approx(0.011 if asks_sonnet else 0.001)


def test_questions_are_well_formed():
    questions = load()
    assert len(questions) >= 30
    assert all((q.sql is None) == (q.result is None) for q in questions)


@pytest.mark.parametrize("q", [q for q in load() if q.sql], ids=lambda q: q.id)
@pytest.mark.data
@pytest.mark.skipif(not config.DB_PATH.exists(), reason="run `study-advisor build` first")
def test_expected_answers_match_the_database(q):
    with closing(sqlite3.connect(config.DB_PATH)) as db:
        assert json.loads(json.dumps(db.execute(q.sql).fetchall())) == q.result


@pytest.mark.data
@pytest.mark.skipif(not config.DB_PATH.exists(), reason="run `study-advisor build` first")
def test_every_wanted_document_exists():
    ids = [document.id for document in load_documents(config.DB_PATH)]
    for q in load():
        for wanted in (item for need in q.relevant for item in need):
            assert search_score.found(question([[wanted]]), ids) == 1, f"{q.id}: {wanted}"
