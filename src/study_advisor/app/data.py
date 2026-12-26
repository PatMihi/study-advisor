"""What the tables show, straight from the database. No model is involved, so it costs nothing."""

import sqlite3
from contextlib import closing

import streamlit as st

from study_advisor import config
from study_advisor.enrich.topics import TOPICS
from study_advisor.rag import documents

KINDS = {
    "subject": "povinný",
    "language": "jazyk na výber",
    "choice": "povinne voliteľný",
    "free": "výberový",
}


def _connect() -> closing[sqlite3.Connection]:
    db = sqlite3.connect(f"{config.DB_PATH.as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


@st.cache_data(ttl=600)
def programmes() -> list[dict]:
    """Programmes with a study plan, bachelor's first, with the share of each topic in percent."""
    with _connect() as db:
        rows = db.execute(
            """SELECT p.*, MAX(s.semester) AS semesters FROM programme p
               JOIN plan_slot s ON s.programme_code = p.code
               GROUP BY p.code ORDER BY p.level, p.name"""
        ).fetchall()
        result = []
        for row in rows:
            credits = documents.topic_credits(db, row["code"])
            shares = {t: round(100 * credits.get(t, 0) / row["plan_credits"]) for t in TOPICS}
            result.append(dict(row) | {"shares": shares})
        return result


@st.cache_data(ttl=600)
def study_plan(code: str) -> dict[int, list[dict]]:
    """The subjects of each semester."""
    with _connect() as db:
        rows = db.execute(
            """SELECT ps.semester, ps.label, ps.credits, ps.kind, s.url FROM plan_slot ps
               LEFT JOIN subject s ON s.code = ps.subject_code
               WHERE ps.programme_code = ? ORDER BY ps.position""",
            (code,),
        ).fetchall()
    plan: dict[int, list[dict]] = {}
    for row in rows:
        plan.setdefault(row["semester"], []).append(
            {
                "Predmet": row["label"],
                "Kredity": row["credits"],
                "Typ": KINDS[row["kind"]],
                "Opis": row["url"] or "",
            }
        )
    return plan


@st.cache_data(ttl=600)
def options(code: str) -> dict[str, list[dict]]:
    """Subjects to choose from, by group of the catalogue. Languages have their own group."""
    with _connect() as db:
        rows = db.execute(
            """SELECT ps.block, ps.name, ps.credits, ps.semester, s.url FROM programme_subject ps
               JOIN subject s ON s.code = ps.subject_code
               WHERE ps.programme_code = ? AND (ps.kind != 'compulsory' OR ps.block = ?)
               ORDER BY ps.kind = 'compulsory', ps.kind, ps.block, ps.name""",
            (code, documents.LANGUAGES),
        ).fetchall()
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["block"], []).append(
            {
                "Predmet": row["name"],
                "Kredity": row["credits"],
                "Semester": documents.SEMESTERS[row["semester"]].removesuffix(" semester"),
                "Opis": row["url"],
            }
        )
    return groups
