"""Read official study plans and link their lines to catalogue subjects.

Plans contain names but no codes. A line is linked when its name matches the programme's
catalogue. Everything else needs a decision written in curated/study_plans.toml.
"""

import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from study_advisor.models import Offering, PlanSlot, StudyPlan

HOURS = r"(?:[-–\d]+/\d+|\d+|ŠS)"
LINE = re.compile(rf"^(?P<label>.+?) (?P<credits>\d{{1,2}})(?: {HOURS})?$")
SEMESTER_TOTAL = re.compile(r"^Medzisúčet (\d)\. semester (\d+)", re.IGNORECASE)
TOTAL = re.compile(r"^Spolu (\d+)")
HEADER_END = re.compile(r"^1\. 2\. 3\. 4\.")
LANGUAGE = re.compile(r"^cudzi jazyk \d")
CHOICE = re.compile(r"^povinne volitelny predmet")
FREE = re.compile(r"^vyberovy predmet")


@dataclass(frozen=True)
class Decisions:
    """Hand-made decisions for one programme."""

    subjects: dict[str, str] = field(default_factory=dict)  # plan name -> subject code
    choices: dict[str, list[str]] = field(default_factory=dict)  # plan name -> catalogue blocks
    not_in_catalogue: list[str] = field(default_factory=list)
    profile_note: str = ""


@dataclass(frozen=True)
class RawLine:
    semester: int
    label: str
    credits: int


def load_decisions(path: Path) -> dict[str, Decisions]:
    return {
        code: Decisions(**values)
        for code, values in tomllib.loads(path.read_text(encoding="utf-8")).items()
    }


def simplify(name: str) -> str:
    """Lower case, no diacritics or punctuation: 'Matematika I.' equals 'matematika i'."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def read_lines(text: str) -> tuple[list[RawLine], dict[int, int], int]:
    """Return plan lines, the stated credits per semester, and the stated total."""
    lines, totals, started, wrapped, pending = [], {}, False, "", []
    for text_line in text.split("\n"):
        if not started:
            started = bool(HEADER_END.match(text_line))
        elif found := TOTAL.match(text_line):
            return lines, totals, int(found[1])
        elif found := SEMESTER_TOTAL.match(text_line):
            semester = int(found[1])
            totals[semester] = int(found[2])
            lines += [RawLine(semester, label, credits) for label, credits in pending]
            pending, wrapped = [], ""
        elif found := LINE.match(f"{wrapped} {text_line}".strip()):
            pending.append((found["label"], int(found["credits"])))
            wrapped = ""
        else:
            wrapped = f"{wrapped} {text_line}".strip()  # a long name continues on the next line
    raise ValueError("The plan has no 'Spolu' line; its layout may have changed")


def _find_subject(line: RawLine, offerings: list[Offering]) -> str | None:
    named = [o for o in offerings if simplify(o.name) == simplify(line.label)]
    if len({o.subject_code for o in named}) > 1:  # e.g. sport: one code per season
        season = "winter" if line.semester % 2 else "summer"
        named = [o for o in named if o.semester == season]
    codes = {o.subject_code for o in named}
    return codes.pop() if len(codes) == 1 else None


def link_plan(
    programme_code: str, text: str, offerings: list[Offering], decisions: Decisions
) -> tuple[StudyPlan, list[str]]:
    """Return the linked plan and the labels that still need a decision."""
    lines, semester_credits, total = read_lines(text)
    known_blocks = {o.block for o in offerings}
    codes = {o.subject_code for o in offerings}
    if unknown := set(decisions.subjects.values()) - codes:
        raise ValueError(f"{programme_code}: decisions use codes not in the catalogue: {unknown}")

    slots, undecided = [], []
    for position, line in enumerate(lines, start=1):
        key = simplify(line.label)
        kind, code, blocks = "subject", None, ()
        if LANGUAGE.match(key):
            kind, blocks = "language", ("Cudzie jazyky",)
        elif CHOICE.match(key):
            kind, blocks = "choice", tuple(decisions.choices.get(line.label, ()))
        elif FREE.match(key):
            kind = "free"
        else:
            code = decisions.subjects.get(line.label) or _find_subject(line, offerings)
        missing = kind == "subject" and not code and line.label not in decisions.not_in_catalogue
        if missing or (kind == "choice" and not blocks):
            undecided.append(line.label)
        if wrong := set(blocks) - known_blocks:
            raise ValueError(f"{programme_code}: unknown catalogue blocks {wrong}")
        slots.append(
            PlanSlot(
                programme_code=programme_code,
                position=position,
                semester=line.semester,
                label=line.label,
                credits=line.credits,
                kind=kind,
                subject_code=code,
                blocks=blocks,
            )
        )
    plan = StudyPlan(
        programme_code=programme_code,
        total_credits=total,
        semester_credits=semester_credits,
        slots=tuple(slots),
    )
    return plan, undecided


def check_plan(plan: StudyPlan, offerings: list[Offering]) -> list[str]:
    """Compare a plan with its own stated totals and with the catalogue."""
    problems, offered = [], {o.subject_code: o for o in offerings}
    for semester, stated in plan.semester_credits.items():
        added = sum(s.credits for s in plan.slots if s.semester == semester)
        if added != stated:
            problems.append(f"semester {semester} adds up to {added}, the plan says {stated}")
    if (added := sum(s.credits for s in plan.slots)) != plan.total_credits:
        problems.append(f"the plan adds up to {added}, it says {plan.total_credits}")
    for slot in plan.slots:
        if (match := offered.get(slot.subject_code)) and match.credits != slot.credits:
            problems.append(f"'{slot.label}': {slot.credits} credits, catalogue {match.credits}")
    return [f"{plan.programme_code}: {problem}" for problem in problems]
