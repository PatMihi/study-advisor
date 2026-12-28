"""Create the SQLite database. It is always rebuilt from scratch, so it never drifts."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from study_advisor.ingest import faculty
from study_advisor.models import (
    Deadline,
    GradeStats,
    Info,
    Offering,
    Prerequisite,
    Profile,
    Programme,
    StudyPlan,
    Subject,
)

SCHEMA = """
CREATE TABLE programme (
    code TEXT PRIMARY KEY, name TEXT NOT NULL, level TEXT NOT NULL, form TEXT NOT NULL,
    academic_year TEXT NOT NULL, url TEXT NOT NULL,
    plan_credits INTEGER,                        -- NULL when there is no official study plan
    graduate TEXT, admission TEXT,               -- NULL when there is none, or info is newer
    profile_note TEXT                            -- warning about an outdated description
);
CREATE TABLE subject (
    code TEXT PRIMARY KEY, name TEXT NOT NULL,
    goal TEXT, outcomes TEXT, outline TEXT, syllabus TEXT, literature TEXT,
    completion_conditions TEXT, workload TEXT, url TEXT NOT NULL,
    language TEXT                                -- needed for the subject, e.g. "slovenský"
);
CREATE TABLE subject_topic (                     -- estimated by a model, see enrich/
    subject_code TEXT NOT NULL REFERENCES subject, topic TEXT NOT NULL,
    score REAL NOT NULL,                         -- 0 = not at all, 3 = a main topic
    PRIMARY KEY (subject_code, topic)
);
CREATE TABLE programme_subject (
    programme_code TEXT NOT NULL REFERENCES programme,
    subject_code TEXT NOT NULL REFERENCES subject,
    name TEXT NOT NULL,                          -- may differ slightly between programmes
    credits INTEGER NOT NULL, years TEXT, semester TEXT, hours TEXT, completion TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('compulsory', 'choice', 'elective')),
    block TEXT NOT NULL, is_final INTEGER NOT NULL, is_profile INTEGER NOT NULL,
    PRIMARY KEY (programme_code, subject_code, block)
);
CREATE TABLE plan_slot (
    programme_code TEXT NOT NULL REFERENCES programme,
    position INTEGER NOT NULL, semester INTEGER NOT NULL, label TEXT NOT NULL,
    credits INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('subject', 'language', 'choice', 'free')),
    subject_code TEXT REFERENCES subject,        -- NULL: a choice, or not in the catalogue
    PRIMARY KEY (programme_code, position)
);
CREATE TABLE plan_slot_block (                   -- blocks whose subjects can fill the slot
    programme_code TEXT NOT NULL, position INTEGER NOT NULL, block TEXT NOT NULL,
    PRIMARY KEY (programme_code, position, block),
    FOREIGN KEY (programme_code, position) REFERENCES plan_slot
);
CREATE TABLE subject_teacher (
    subject_code TEXT NOT NULL REFERENCES subject, teacher TEXT NOT NULL,
    PRIMARY KEY (subject_code, teacher)
);
CREATE TABLE grade_stats (
    subject_code TEXT NOT NULL REFERENCES subject,
    version INTEGER NOT NULL,                    -- year the information sheet was issued
    students INTEGER NOT NULL,
    shares TEXT NOT NULL,                        -- JSON, e.g. {"A": 10.69, "FX": 7.89}
    PRIMARY KEY (subject_code, version)
);
CREATE TABLE prerequisite (
    subject_code TEXT NOT NULL REFERENCES subject, requires TEXT NOT NULL,
    PRIMARY KEY (subject_code, requires)
);
CREATE TABLE info (                              -- short texts about the faculty
    id TEXT PRIMARY KEY, topic TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL,
    url TEXT NOT NULL, valid TEXT NOT NULL, copied TEXT NOT NULL,
    levels TEXT NOT NULL, programmes TEXT NOT NULL   -- JSON lists, [] = all
);
CREATE TABLE deadline (
    id TEXT PRIMARY KEY, topic TEXT NOT NULL, event TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT NOT NULL,      -- 2027-04-30, both days included
    academic_year TEXT NOT NULL, url TEXT NOT NULL, copied TEXT NOT NULL, levels TEXT NOT NULL
);
"""


@dataclass
class Dataset:
    programmes: list[Programme]
    subjects: list[Subject]
    offerings: list[Offering]
    teachers: dict[str, list[str]]
    grades: list[GradeStats] = field(default_factory=list)
    prerequisites: list[Prerequisite] = field(default_factory=list)
    profiles: list[Profile] = field(default_factory=list)
    plans: list[StudyPlan] = field(default_factory=list)
    languages: dict[str, str] = field(default_factory=dict)
    topics: dict[str, dict] = field(default_factory=dict)
    info: list[Info] = field(default_factory=list)
    deadlines: list[Deadline] = field(default_factory=list)


def _insert(db: sqlite3.Connection, table: str, rows: list[dict]) -> None:
    if rows:
        columns = ", ".join(rows[0])
        values = ", ".join(f":{name}" for name in rows[0])
        db.executemany(f"INSERT INTO {table} ({columns}) VALUES ({values})", rows)


def _with_json(record: Info | Deadline) -> dict:
    row = record.model_dump(mode="json")
    return {
        k: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v for k, v in row.items()
    }


def build(data: Dataset, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    fresh.unlink(missing_ok=True)
    plans = {plan.programme_code: plan for plan in data.plans}
    profiles = {profile.programme_code: profile for profile in data.profiles}

    with closing(sqlite3.connect(fresh)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        programmes = []
        for programme in data.programmes:
            plan, profile = plans.get(programme.code), profiles.get(programme.code)
            texts = {
                part: getattr(profile, part)
                if profile and not faculty.replaced(part, programme, data.info)
                else None
                for part in faculty.REPLACES
            }
            programmes.append(
                programme.model_dump()
                | {
                    "plan_credits": plan.total_credits if plan else None,
                    "profile_note": (profile.note or None) if texts["graduate"] else None,
                }
                | texts
            )
        _insert(db, "programme", programmes)
        _insert(
            db,
            "subject",
            [s.model_dump() | {"language": data.languages.get(s.code)} for s in data.subjects],
        )
        _insert(
            db,
            "subject_topic",
            [
                {"subject_code": s.code, "topic": topic, "score": score}
                for s in data.subjects
                if s.code in data.topics
                for topic, score in data.topics[s.code]["scores"].items()
            ],
        )
        _insert(db, "programme_subject", [o.model_dump() for o in data.offerings])
        slots = [slot for plan in data.plans for slot in plan.slots]
        _insert(db, "plan_slot", [s.model_dump(exclude={"blocks"}) for s in slots])
        _insert(
            db,
            "plan_slot_block",
            [
                {"programme_code": s.programme_code, "position": s.position, "block": block}
                for s in slots
                for block in s.blocks
            ],
        )
        _insert(
            db,
            "subject_teacher",
            [
                {"subject_code": code, "teacher": name}
                for code, names in data.teachers.items()
                for name in names
            ],
        )
        _insert(
            db,
            "grade_stats",
            [g.model_dump() | {"shares": json.dumps(g.shares)} for g in data.grades],
        )
        _insert(db, "prerequisite", [p.model_dump() for p in data.prerequisites])
        _insert(db, "info", [_with_json(item) for item in data.info])
        _insert(db, "deadline", [_with_json(item) for item in data.deadlines])
    fresh.replace(path)  # the old database stays in place if anything above fails
