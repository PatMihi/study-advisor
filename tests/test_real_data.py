"""Checks on the real database. Skipped until `study-advisor build` has been run."""

import json
import sqlite3
from contextlib import closing

import pytest

from study_advisor import config

pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not config.DB_PATH.exists(), reason="run `study-advisor build` first"),
]


@pytest.fixture(scope="module")
def db():
    with closing(sqlite3.connect(f"file:{config.DB_PATH.as_posix()}?mode=ro", uri=True)) as db:
        yield db


def one(db, sql, *values):
    return db.execute(sql, values).fetchone()[0]


def test_expected_size(db):
    assert one(db, "SELECT count(*) FROM programme") == 11
    assert one(db, "SELECT count(*) FROM subject") == 311
    assert one(db, "SELECT count(*) FROM programme_subject") == 447


def test_every_study_plan_reaches_its_official_total(db):
    totals = dict(
        db.execute("SELECT programme_code, sum(credits) FROM plan_slot GROUP BY programme_code")
    )
    assert totals == {
        "bDSE_22": 180,
        "bDAK_25": 240,
        "bHI_22": 180,
        "bUC_22": 180,
        "iAKT_22": 120,
        "iDSE_22": 120,
        "iIM_22": 120,
        "iUA_22": 120,
    }


def test_every_compulsory_subject_is_in_the_plan(db):
    """Languages are listed as compulsory but are really a choice, so they are left out."""
    missing = db.execute("""
        SELECT ps.programme_code, ps.name FROM programme_subject ps
        JOIN programme p ON p.code = ps.programme_code AND p.plan_credits IS NOT NULL
        WHERE ps.kind = 'compulsory' AND ps.block != 'Cudzie jazyky' AND NOT EXISTS (
            SELECT 1 FROM plan_slot s
            WHERE s.programme_code = ps.programme_code AND s.subject_code = ps.subject_code)
    """).fetchall()
    assert missing == []


def test_every_choice_has_options(db):
    empty = db.execute("""
        SELECT s.programme_code, s.label FROM plan_slot s
        WHERE s.kind IN ('choice', 'language') AND NOT EXISTS (
            SELECT 1 FROM plan_slot_block b JOIN programme_subject ps
              ON ps.programme_code = b.programme_code AND ps.block = b.block
            WHERE b.programme_code = s.programme_code AND b.position = s.position)
    """).fetchall()
    assert empty == []


def test_known_grades(db):
    """Read by hand from the information sheet."""
    row = db.execute(
        "SELECT students, shares FROM grade_stats WHERE subject_code = 'IIA21100'"
    ).fetchone()
    assert row[0] == 1357
    assert json.loads(row[1])["FX"] == 7.89


def test_no_email_addresses(db):
    for table in ("programme", "subject", "subject_teacher"):
        for row in db.execute(f"SELECT * FROM {table}"):
            assert not any("@euba.sk" in str(value) for value in row), row[0]
