"""Take the parts that matter to applicants from the programme descriptions.

The careers section ("Uplatniteľnosť") is left out on purpose: it mostly lists named graduates
and their employers, which is personal data. The graduate profile covers careers in general.
"""

import re

from study_advisor.models import Profile

# Section title -> title of the next section. Numbers differ between files, so titles are used.
SECTIONS = {
    "graduate": ("Profil absolventa a ciele", "Uplatniteľnosť"),
    "admission": ("Požadované schopnosti a predpoklady", "Spätná väzba"),
}
# Two long footnotes land in the middle of the graduate profile, up to the page number.
FOOTNOTE = re.compile(r"^3 Rozumejú sa jazyky.*?^\d{1,2}$\n", re.MULTILINE | re.DOTALL)
PAGE_NUMBER = re.compile(r"^\d{1,2}$\n?", re.MULTILINE)
EMAIL = re.compile(r"\S+@\S+\.\w+")


def section(text: str, start: str, end: str) -> str:
    pattern = rf"^\d{{1,2}}\. {start}[^\n]*\n(.*?)^\d{{1,2}}\. {end}"
    found = re.search(pattern, text, re.MULTILINE | re.DOTALL)
    return found[1].strip() if found else ""


def parse_profile(programme_code: str, text: str, note: str = "") -> Profile:
    text = PAGE_NUMBER.sub("", FOOTNOTE.sub("", text))
    parts = {name: EMAIL.sub("", section(text, *titles)) for name, titles in SECTIONS.items()}
    return Profile(programme_code=programme_code, note=note, **parts)
