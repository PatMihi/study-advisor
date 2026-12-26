"""Turn database rows into documents: the pieces of text that search can find.

A subject is one document. Most are about 1,000 tokens, so splitting would only separate a
subject's name from its content. Programme descriptions are long, so they are split.
Overviews are written from the database. They answer questions about a whole programme, which no
single subject or description can.
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

CHUNK_CHARS = 1800
OVERLAP_LINES = 2

KINDS = {"compulsory": "povinný", "choice": "povinne voliteľný", "elective": "výberový"}
LANGUAGES = "Cudzie jazyky"  # the name of this block in the catalogue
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


def _kind(offering: sqlite3.Row) -> str:
    """The catalogue calls every language compulsory, but students choose which one to take."""
    if offering["block"] == LANGUAGES:
        return "jeden z cudzích jazykov na výber"
    return KINDS[offering["kind"]]


def _credits(number: int) -> str:
    return f"{number} {'kredit' if number == 1 else 'kredity' if number < 5 else 'kreditov'}"


def _when(offering: sqlite3.Row) -> str:
    """The study plan knows the exact semester. Optional subjects have at most a year."""
    season = SEMESTERS[offering["semester"]]
    if planned := offering["planned_semester"]:
        return f"{(planned + 1) // 2}. ročník, {planned}. semester štúdia ({season})"
    years = offering["years"].replace(", ", ". alebo ")
    return f"{f'{years}. ročník, ' if years else ''}{season}"


def _grades(grades: sqlite3.Row | None) -> list[str]:
    shares = json.loads(grades["shares"]) if grades else {}
    if "FX" not in shares:
        return []
    spread = ", ".join(f"{grade} {share:.0f} %" for grade, share in shares.items())
    return [
        f"Rozdelenie známok z {grades['students']} hodnotených študentov: {spread}. "
        "FX znamená, že študent neprešiel."
    ]


def subject_facts(
    subject: sqlite3.Row, offerings: list[sqlite3.Row], grades: sqlite3.Row | None = None
) -> str:
    lines = [f"Predmet: {subject['name']} ({subject['code']})", "Ponúkajú ho programy:"]
    lines += [
        f"- {o['programme']} ({o['level']}, {o['form']}): {_kind(o)}, "
        f"{_credits(o['credits'])}, {_when(o)}"
        for o in offerings
    ]
    return "\n".join(lines + _grades(grades))


def subject_text(
    subject: sqlite3.Row, offerings: list[sqlite3.Row], grades: sqlite3.Row | None = None
) -> str:
    """Start with the name and facts, so that they are part of what is searched and answered."""
    parts = [
        ("Cieľ", subject["goal"]),
        ("Výsledky vzdelávania", subject["outcomes"]),
        # The syllabus mostly repeats the outline in more words, so it is only a substitute.
        ("Osnova", subject["outline"] or subject["syllabus"]),
    ]
    content = [f"{title}: {text}" for title, text in parts if text]
    return "\n".join([subject_facts(subject, offerings, grades), *content])


def offerings(db: sqlite3.Connection, subject_code: str) -> list[sqlite3.Row]:
    """The programmes that have this subject."""
    return db.execute(
        """SELECT ps.*, p.name AS programme, p.level, p.form,
                  (SELECT MIN(semester) FROM plan_slot s WHERE s.subject_code = ps.subject_code
                   AND s.programme_code = ps.programme_code) AS planned_semester
           FROM programme_subject ps
           JOIN programme p ON p.code = ps.programme_code
           WHERE ps.subject_code = ? ORDER BY ps.programme_code""",
        (subject_code,),
    ).fetchall()


def latest_grades(db: sqlite3.Connection, subject_code: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM grade_stats WHERE subject_code = ? ORDER BY version DESC", (subject_code,)
    ).fetchone()


def load_documents(db_path: Path) -> list[Document]:
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        return _subjects(db) + _programmes(db) + _overviews(db)


def _subjects(db: sqlite3.Connection) -> list[Document]:
    documents = []
    for subject in db.execute("SELECT * FROM subject ORDER BY code"):
        if not any(subject[part] for part in ("goal", "outcomes", "outline", "syllabus")):
            continue  # theses and state exams have no content to search
        offered = offerings(db, subject["code"])
        grades = latest_grades(db, subject["code"])
        documents.append(
            Document(
                id=f"subject/{subject['code']}",
                text=subject_text(subject, offered, grades),
                metadata={
                    "type": "subject",
                    "title": subject["name"],
                    "code": subject["code"],
                    "programmes": [o["programme_code"] for o in offered],
                    "levels": sorted({o["level"] for o in offered}),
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


def _overviews(db: sqlite3.Connection) -> list[Document]:
    """One text per programme with a study plan, and one text listing all programmes."""
    programmes = db.execute(
        """SELECT p.*, MAX(s.semester) AS semesters FROM programme p
           LEFT JOIN plan_slot s ON s.programme_code = p.code
           GROUP BY p.code ORDER BY p.level, p.name, p.form"""
    ).fetchall()
    documents = [_faculty_overview(programmes)]
    for row in programmes:
        if not row["semesters"]:
            continue  # doctoral programmes have no study plan
        slots = db.execute(
            "SELECT * FROM plan_slot WHERE programme_code = ? ORDER BY position", (row["code"],)
        ).fetchall()
        lines = [
            f"Prehľad študijného programu: {row['name']} ({row['level']}, {row['form']})",
            f"Dĺžka: {_length(row)}.",
            "Študijný plán po semestroch, v zátvorke kredity (úplný zoznam povinných predmetov):",
        ]
        for semester in range(1, row["semesters"] + 1):
            names = [f"{s['label']} ({s['credits']})" for s in slots if s["semester"] == semester]
            year = (semester + 1) // 2
            lines.append(f"{year}. ročník, {semester}. semester: {', '.join(names)}")
        lines += _options(db, row["code"])
        documents.append(
            Document(
                id=f"programme/{row['code']}/overview",
                text="\n".join(lines),
                metadata={
                    "type": "overview",
                    "title": f"{row['name']} ({row['level']}) – Prehľad programu",
                    "code": row["code"],
                    "programmes": [row["code"]],
                    "levels": [row["level"]],
                    "url": row["url"],
                },
            )
        )
    return documents


def _options(db: sqlite3.Connection, programme_code: str) -> list[str]:
    """Subjects to choose from, in the groups of the catalogue."""
    lines = []
    branches = db.execute(
        """SELECT DISTINCT block FROM plan_slot_block b WHERE programme_code = ? AND
           (SELECT COUNT(*) FROM plan_slot_block o WHERE o.programme_code = b.programme_code
            AND o.position = b.position) > 1 ORDER BY block""",
        (programme_code,),
    ).fetchall()
    if branches:  # the same places in the plan can be filled from several groups
        names = ", ".join(b["block"] for b in branches)
        lines.append(
            f"Zamerania: po prvom semestri si študent vyberie jedno z {len(branches)} zameraní "
            f"({names}) a študuje povinne voliteľné predmety z neho."
        )
    for kind, title in (("choice", "Povinne voliteľné"), ("elective", "Výberové")):
        rows = db.execute(
            """SELECT DISTINCT block, name FROM programme_subject
               WHERE programme_code = ? AND kind = ? ORDER BY block, name""",
            (programme_code, kind),
        ).fetchall()
        blocks = list(dict.fromkeys(row["block"] for row in rows))
        for block in blocks:
            names = ", ".join(row["name"] for row in rows if row["block"] == block)
            group = f", skupina {block}" if len(blocks) > 1 else ""
            lines.append(f"{title} predmety na výber{group}: {names}")
    return lines


def _length(row: sqlite3.Row) -> str:
    years = row["semesters"] // 2
    return f"{years} {'roky' if years < 5 else 'rokov'}, {row['plan_credits']} kreditov"


def _faculty_overview(programmes: list[sqlite3.Row]) -> Document:
    lines = ["Zoznam všetkých študijných programov Fakulty hospodárskej informatiky (úplný):"]
    for row in programmes:
        length = _length(row) if row["semesters"] else "dĺžka v podkladoch nie je"
        lines.append(f"- {row['name']} ({row['level']}, {row['form']}): {length}")
    return Document(
        id="faculty/programmes",
        text="\n".join(lines),
        metadata={
            "type": "overview",
            "title": "Zoznam študijných programov fakulty",
            "code": "FHI",
            "programmes": [row["code"] for row in programmes],
            "levels": sorted({row["level"] for row in programmes}),
            "url": "https://fhi.euba.sk",
        },
    )


def fingerprint_source(document: Document, model: str) -> str:
    """Everything that decides the stored result; used to notice what changed."""
    return json.dumps([model, document.text, document.metadata], ensure_ascii=False)
