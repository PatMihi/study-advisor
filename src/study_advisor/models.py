"""The clean data types that every later step relies on."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Kind = Literal["compulsory", "choice", "elective"]
SlotKind = Literal["subject", "language", "choice", "free"]


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Programme(Record):
    code: str
    name: str
    level: str
    form: str
    academic_year: str
    url: str


class Subject(Record):
    """A subject, stored once however many programmes use it."""

    code: str
    name: str
    goal: str
    outcomes: str
    outline: str
    syllabus: str
    literature: str
    completion_conditions: str
    workload: str
    url: str


class Offering(Record):
    """A subject as offered by one programme. Credits and year belong here, not to the subject."""

    programme_code: str
    subject_code: str
    name: str
    credits: int
    years: str
    semester: Literal["winter", "summer", ""]
    hours: str
    completion: str
    kind: Kind
    block: str
    is_final: bool
    is_profile: bool


class GradeStats(Record):
    """Share of each result in percent. `version` is the year the subject's sheet was issued."""

    subject_code: str
    version: int
    students: int
    shares: dict[str, float]


class Prerequisite(Record):
    subject_code: str
    requires: str


class Profile(Record):
    programme_code: str
    graduate: str
    admission: str
    note: str


class PlanSlot(Record):
    """One line of an official study plan."""

    programme_code: str
    position: int
    semester: int
    label: str
    credits: int
    kind: SlotKind
    subject_code: str | None = None
    blocks: tuple[str, ...] = ()


class StudyPlan(Record):
    programme_code: str
    total_credits: int
    semester_credits: dict[int, int]
    slots: tuple[PlanSlot, ...]
