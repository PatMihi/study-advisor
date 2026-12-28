"""Tests of the facts in curated/faculty_info.toml. They need no downloaded data."""

import re
import sqlite3
from datetime import date

import pytest

from study_advisor import config
from study_advisor.agent import advisor, facts
from study_advisor.ingest import db, faculty
from study_advisor.models import Programme
from study_advisor.rag import documents
from study_advisor.rag.prompt import Source

INFO, DEADLINES = faculty.load(config.FACULTY_INFO)


def programme(code: str, level: str) -> Programme:
    return Programme(code=code, name=code, level=level, form="denná", academic_year="x", url="u")


PROGRAMMES = [
    programme("bDSE_22", "bakalársky"),
    programme("bDAK_25", "bakalársky"),
    programme("bHI_22", "bakalársky"),
    programme("iDSE_22", "inžiniersky / magisterský"),
    programme("dUC_22", "doktorandský"),
]


@pytest.fixture
def database(monkeypatch, tmp_path):
    path = tmp_path / "test.sqlite"
    data = db.Dataset(PROGRAMMES, [], [], {}, info=INFO, deadlines=DEADLINES)
    db.build(data, path)
    monkeypatch.setattr(config, "DB_PATH", path)
    monkeypatch.setattr(facts, "today", lambda: date(2026, 12, 28))
    return path


def test_file_has_no_mistakes_and_no_contacts():
    assert faculty.check(INFO, DEADLINES, PROGRAMMES) == []
    text = config.FACULTY_INFO.read_text(encoding="utf-8")
    assert not re.search(r"\S+@\S+\.\w+|\+421", text)


def test_mistakes_are_reported():
    wrong = INFO[0].model_copy(update={"levels": ("magister",)})
    late = DEADLINES[0].model_copy(update={"end": date(2020, 1, 1)})
    problems = faculty.check([wrong, wrong], [late], PROGRAMMES)
    assert any("twice" in p for p in problems)
    assert any("magister" in p for p in problems)
    assert any("ends before" in p for p in problems)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (date(2026, 12, 28), "dní do začiatku: 4"),
        (date(2027, 1, 1), "dní do konca: 119"),
        (date(2027, 4, 30), "dní do konca: 0"),
        (date(2027, 5, 1), "UŽ UPLYNULO"),
    ],
)
def test_deadlines_are_compared_with_today(database, monkeypatch, now, expected):
    monkeypatch.setattr(facts, "today", lambda: now)
    source = facts.faculty_info("prijímanie", "bakalársky")[-1]
    [line] = [x for x in source.text.splitlines() if "Podávanie prihlášok" in x]
    assert "1. 1. 2027 až 30. 4. 2027" in line and expected in line


def test_only_texts_for_the_level_are_given(database):
    ids = [source.id for source in facts.faculty_info("prijímanie", "inžiniersky")]
    assert "info/prijimanie_ing" in ids and "info/terminy_prijimanie" in ids
    assert "info/prijimacia_skuska_bc" not in ids
    assert "bakalárske štúdium a" not in facts.faculty_info("prijímanie", "inžiniersky")[-1].text


def test_newer_texts_replace_the_catalogue(database):
    master = facts.programme("iDSE_22", "admission")
    assert "vážený priemer" in master.text and "Termíny" in master.text
    assert "2027-2028" in master.url
    assert "platená stáž" in facts.programme("bDAK_25", "graduate").text
    assert facts.programme("bHI_22", "graduate") is None  # the catalogue would have it
    assert facts.programme("dUC_22", "admission") is None  # the rules are not about doctorates
    assert faculty.replaced("admission", PROGRAMMES[2], INFO)
    assert not faculty.replaced("admission", PROGRAMMES[4], INFO)
    assert not faculty.replaced("graduate", PROGRAMMES[2], INFO)


def test_each_text_can_be_searched(database):
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        found = {document.id: document for document in documents._info(connection)}
    connection.close()
    assert len(found) == len(INFO)
    assert found["info/prijimanie_ing"].metadata["levels"] == ["inžiniersky / magisterský"]
    assert len(found["info/erasmus"].metadata["levels"]) == 3


def test_made_up_links_are_removed_and_real_ones_stay():
    url = "https://euba.sk/vzorovytest/"
    source = Source(id="info/x", title="x", code="x", url="https://u.sk/a", text=url, score=1)
    text = f"Pozri [testy]({url}) a [iné](https://euba.sk/nic). Aj {url}, https://zle.sk. [x]"
    text = advisor.without_made_up_links(text, [source])
    assert text == f"Pozri [testy]({url}) a iné. Aj {url},  [x]"
    text, _ = advisor.number_citations(text, [source])
    assert text == f"Pozri [testy]({url}) a iné. Aj {url},  [1]"
