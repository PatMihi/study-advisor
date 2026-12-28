"""Read facts about the faculty from curated/faculty_info.toml: admission, dates, dormitories.

They come from web pages and documents of very different shapes, partly from pictures. A few short
texts written once and checked by a person are safer than a parser for each page.
"""

import tomllib
from collections.abc import Collection
from pathlib import Path
from urllib.parse import quote

from study_advisor.models import Deadline, Info, Programme

# These topics are newer than the same texts in the catalogue and replace them.
REPLACES = {"admission": "prijímanie", "graduate": "profil absolventa"}


def _address(url: str) -> str:
    """Some file names contain letters with accents, which must be encoded in a link."""
    return quote(url, safe=":/?&=#%")


def load(path: Path) -> tuple[list[Info], list[Deadline]]:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    info = [
        Info(**row | {"url": _address(row["url"]), "text": row["text"].strip()})
        for row in raw["info"]
    ]
    sources = raw["deadline_source"]
    deadlines = [Deadline(**row, **sources[row["topic"]]) for row in raw["deadline"]]
    return info, deadlines


def check(info: list[Info], deadlines: list[Deadline], programmes: list[Programme]) -> list[str]:
    """Mistakes that a person can make in the file."""
    ids = [record.id for record in [*info, *deadlines]]
    problems = [f"faculty info: '{id}' is there twice" for id in set(ids) if ids.count(id) > 1]
    codes, levels = {p.code for p in programmes}, {p.level for p in programmes}

    def unknown(id: str, values: Collection[str], known: set[str]) -> None:
        problems.extend(f"faculty info: '{id}' has unknown '{v}'" for v in set(values) - known)

    for item in info:
        unknown(item.id, item.programmes, codes)
        unknown(item.id, item.levels, levels)
    for deadline in deadlines:
        unknown(deadline.id, deadline.levels, levels)
        if deadline.end < deadline.start:
            problems.append(f"faculty info: '{deadline.id}' ends before it starts")
    return problems


def replaced(part: str, programme: Programme, info: list[Info]) -> bool:
    """Whether the older text of the catalogue must not be used for this programme."""
    return any(
        item.topic == REPLACES[part]
        and (item.levels or item.programmes)
        and (not item.levels or programme.level in item.levels)
        and (not item.programmes or programme.code in item.programmes)
        for item in info
    )
