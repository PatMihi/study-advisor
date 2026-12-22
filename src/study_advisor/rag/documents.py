"""Turn database rows into documents: the pieces of text that search can find.

A subject is one document. Most are about 1,000 tokens, so splitting would only separate a
subject's name from its content. Programme descriptions are long, so they are split.
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

CHUNK_CHARS = 1800
OVERLAP_LINES = 2

KINDS = {"compulsory": "povinný", "choice": "povinne voliteľný", "elective": "výberový"}
SEMESTERS = {"winter": "zimný semester", "summer": "letný semester", "": "semester neuvedený"}
SECTIONS = {"graduate": "Profil absolventa", "admission": "Prijímacie konanie"}


@dataclass(frozen=True)
class Document:
    id: str
    text: str
    metadata: dict[str, str | list[str]]


def split(text: str) -> list[str]:
    """Split on line ends. Neighbouring chunks share a few lines, so no sentence is lost."""
    chunks, current = [], []
    for line in text.split("\n"):
        if current and sum(len(x) + 1 for x in current) + len(line) > CHUNK_CHARS:
            chunks.append("\n".join(current))
            current = current[-OVERLAP_LINES:]
        current.append(line)
    return [*chunks, "\n".join(current)]


def subject_text(subject: sqlite3.Row, offerings: list[sqlite3.Row]) -> str:
    """Start with the name and facts, so that they are part of what is searched and answered."""
    lines = [f"Predmet: {subject['name']} ({subject['code']})", "Ponúkajú ho programy:"]
    lines += [
        f"- {o['programme']} ({o['level']}, {o['form']}): {KINDS[o['kind']]}, "
        f"{o['credits']} kreditov, {SEMESTERS[o['semester']]}"
        for o in offerings
    ]
    parts = [
        ("Cieľ", subject["goal"]),
        ("Výsledky vzdelávania", subject["outcomes"]),
        # The syllabus mostly repeats the outline in more words, so it is only a substitute.
        ("Osnova", subject["outline"] or subject["syllabus"]),
    ]
    lines += [f"{title}: {text}" for title, text in parts if text]
    return "\n".join(lines)


def load_documents(db_path: Path) -> list[Document]:
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        return _subjects(db) + _programmes(db)


def _subjects(db: sqlite3.Connection) -> list[Document]:
    documents = []
    for subject in db.execute("SELECT * FROM subject ORDER BY code"):
        if not any(subject[part] for part in ("goal", "outcomes", "outline", "syllabus")):
            continue  # theses and state exams have no content to search
        offerings = db.execute(
            """SELECT ps.*, p.name AS programme, p.level, p.form FROM programme_subject ps
               JOIN programme p ON p.code = ps.programme_code
               WHERE ps.subject_code = ? ORDER BY ps.programme_code""",
            (subject["code"],),
        ).fetchall()
        documents.append(
            Document(
                id=f"subject/{subject['code']}",
                text=subject_text(subject, offerings),
                metadata={
                    "type": "subject",
                    "title": subject["name"],
                    "code": subject["code"],
                    "programmes": [o["programme_code"] for o in offerings],
                    "levels": sorted({o["level"] for o in offerings}),
                    "url": subject["url"],
                },
            )
        )
    return documents


def _programmes(db: sqlite3.Connection) -> list[Document]:
    documents = []
    for row in db.execute("SELECT * FROM programme ORDER BY code"):
        for section, title in SECTIONS.items():
            for number, chunk in enumerate(split(row[section]) if row[section] else [], start=1):
                heading = f"Študijný program: {row['name']} ({row['level']}, {row['form']})"
                note = row["profile_note"] if section == "graduate" else None
                lines = [heading, f"{title}:", *([f"Upozornenie: {note}"] if note else []), chunk]
                documents.append(
                    Document(
                        id=f"programme/{row['code']}/{section}/{number}",
                        text="\n".join(lines),
                        metadata={
                            "type": "programme",
                            "title": f"{row['name']} ({row['level']}) – {title}",
                            "code": row["code"],
                            "programmes": [row["code"]],
                            "levels": [row["level"]],
                            "url": row["url"],
                        },
                    )
                )
    return documents


def fingerprint_source(document: Document, model: str) -> str:
    """Everything that decides the stored result; used to notice what changed."""
    return json.dumps([model, document.text, document.metadata], ensure_ascii=False)
