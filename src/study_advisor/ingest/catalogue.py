"""Turn the catalogue's JSON into clean programmes, subjects and offerings."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from study_advisor import config
from study_advisor.models import Kind, Offering, Programme, Subject

# "" is the scientific part of doctoral programmes, which has no type but is compulsory.
KINDS: dict[str, Kind] = {"A": "compulsory", "B": "choice", "C": "elective", "": "compulsory"}
SEMESTERS = {"Z": "winter", "L": "summer", "": ""}
FINAL_PART = "Štátne skúšky"

# Our field name -> the catalogue's. The catalogue repeats each text under several names.
TEXTS = {
    "goal": "goal",
    "outcomes": "learningOutcomes",
    "outline": "briefOutline",
    "syllabus": "syllabus",
    "literature": "recommendedLiterature",
    "completion_conditions": "completionConditions",
    "workload": "studentWorkload",
}

Row = dict[str, Any]


def _rows(path: Path) -> list[Row]:
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    return [row for row in rows if row["facultyCode"] == config.FACULTY]


def load_programmes(path: Path) -> list[Programme]:
    return [
        Programme(
            code=row["code"],
            name=row["name"],
            level=row["level"],
            form=row["form"],
            academic_year=row["academicYear"],
            url=f"{config.CATALOGUE_URL}/fakulta/{row['facultySlug']}/{row['slug']}",
        )
        for row in _rows(path)
    ]


def to_subject(rows: list[Row]) -> Subject:
    """Merge the rows of one subject: most common name, longest version of each text."""
    names = Counter(row["name"].strip() for row in rows)
    texts = {
        ours: max(((row.get(theirs) or "").strip() for row in rows), key=len)
        for ours, theirs in TEXTS.items()
    }
    code = rows[0]["code"]
    return Subject(
        code=code,
        name=names.most_common(1)[0][0],
        url=f"{config.CATALOGUE_URL}/predmet/{code}",
        **texts,
    )


def to_offering(row: Row) -> Offering:
    return Offering(
        programme_code=row["programmeCode"],
        subject_code=row["code"],
        name=row["name"].strip(),
        credits=int(row["credits"]),
        years=row["yearOfStudy"],
        semester=SEMESTERS[row["semester"]],
        hours=row["range"],
        completion=row["completion"],
        kind=KINDS[row["typeShort"]],
        block=row["blockName"],
        is_final=row["partName"] == FINAL_PART,
        is_profile=bool(row["profileSubject"]),
    )


def load_subjects(path: Path) -> tuple[list[Subject], list[Offering], dict[str, list[str]]]:
    """Return subjects, offerings, and teacher names for each subject code."""
    rows = _rows(path)
    by_code: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_code[row["code"]].append(row)

    # Names only: the catalogue also has e-mails, which this project must not keep.
    teachers = {
        code: sorted({t["name"] for row in group for t in row.get("teacherPeople") or []})
        for code, group in by_code.items()
    }
    return (
        [to_subject(group) for group in by_code.values()],
        [to_offering(row) for row in rows],
        teachers,
    )
