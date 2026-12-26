"""Read grade statistics, prerequisites and languages from the subject information sheets."""

import re

from study_advisor.models import GradeStats, Prerequisite

SHEET_START = re.compile(r"^INFORMAČNÝ LIST PREDMETU", re.MULTILINE)
CODE = re.compile(r"Kód predmetu:\s*[^/]*/\s*(\S+)/(\d{2})\s")
PREREQUISITES = re.compile(r"Podmieňujúce predmety:(.*?)Podmienky na", re.DOTALL)
GRADES = re.compile(
    r"Celkový počet hodnotených študentov:\s*(\d+)\s*\n(.*?)(?=Vyučujúci|Dátum schválenia)",
    re.DOTALL,
)
LANGUAGE = re.compile(r"na absolvovanie predmetu:(.*?)Poznámky:", re.DOTALL)
LANGUAGES = {
    "slovenský": "sloven",
    "anglický": "angl|engl",
    "nemecký": "nemec",
    "ruský": "rušt|rusk",
    "španielsky": "španiel",
    "francúzsky": "franc",
}
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def parse_languages(text: str) -> dict[str, str]:
    """Languages needed for each subject. Sheets write them in many ways: "english", "slovenský"."""
    found = {}
    for sheet in SHEET_START.split(text)[1:]:
        code, language = CODE.search(sheet), LANGUAGE.search(sheet)
        if code and language:
            words = language[1].lower()
            known = [name for name, stem in LANGUAGES.items() if re.search(stem, words)]
            found[code[1]] = ", ".join(known)
    return found


def parse_sheets(text: str) -> tuple[list[GradeStats], list[Prerequisite], list[str]]:
    """Return grades, prerequisites, and the codes whose grades could not be read."""
    grades, prerequisites, unreadable = [], [], []
    for sheet in SHEET_START.split(text)[1:]:
        code_match = CODE.search(sheet)
        if not code_match:
            unreadable.append(sheet[:80].replace("\n", " "))
            continue
        code, version = code_match[1], 2000 + int(code_match[2])

        if (found := PREREQUISITES.search(sheet)) and (requires := " ".join(found[1].split())):
            prerequisites.append(Prerequisite(subject_code=code, requires=requires))

        found = GRADES.search(sheet)
        if not found:
            unreadable.append(code)
            continue
        students, tokens = int(found[1]), found[2].split()
        labels = [t for t in tokens if not NUMBER.fullmatch(t)]
        values = [float(t) for t in tokens if NUMBER.fullmatch(t)]
        # A subject nobody has finished yet has all zeros.
        if len(labels) != len(values) or (students and abs(sum(values) - 100) > 0.5):
            unreadable.append(code)
            continue
        shares = dict(zip(labels, values, strict=True)) if students else {}
        grades.append(
            GradeStats(subject_code=code, version=version, students=students, shares=shares)
        )
    return grades, prerequisites, unreadable
