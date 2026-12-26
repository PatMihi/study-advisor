"""Fast tests on small made-up samples. No downloads needed."""

import pytest

from study_advisor.ingest import catalogue, plans, profiles, sheets
from study_advisor.ingest.download import looks_valid
from study_advisor.models import Offering

PLAN = """Bakalárske štúdium - denné Počet
1. 2. 3. 4. 5. 6.
Matematika I. 7 2/2
Informačné technológie v inteligentných
podnikoch I. 3 -/2
Telovýchovné aktivity 1 -/2
Medzisúčet 1. Semester 11 20
Výberový predmet 1 4 2
Povinne voliteľný predmet I 3 -/2
Cudzí jazyk 1 II. 3 -/2
Telovýchovné aktivity 1 -/2
Bakalárska práca 10 ŠS
Medzisúčet 2. semester 21 18
Spolu 32 20 18
Skupiny povinne voliteľných predmetov
Internet vecí 3 -/2
"""


def offering(code: str, name: str, credits: int = 7, semester: str = "winter", block: str = "P"):
    return Offering(
        programme_code="X",
        subject_code=code,
        name=name,
        credits=credits,
        years="1",
        semester=semester,
        hours="2P + 2C",
        completion="S",
        kind="compulsory",
        block=block,
        is_final=False,
        is_profile=False,
    )


OFFERINGS = [
    offering("MAT", "Matematika I"),
    offering("TVZ", "Telovýchovné aktivity", 1),
    offering("TVL", "Telovýchovné aktivity", 1, "summer"),
    offering("IOT", "Internet vecí", 3, "summer", "PV 1"),
    offering("BP", "Bakalárska práca", 10, ""),
]
LANGUAGE = offering("EN", "Cj 1 - anglický jazyk", 3, "summer", "Cudzie jazyky")
DECISIONS = plans.Decisions(
    choices={"Povinne voliteľný predmet I": ["PV 1"]},
    not_in_catalogue=["Informačné technológie v inteligentných podnikoch I."],
)


def test_plan_lines_and_totals():
    lines, totals, total = plans.read_lines(PLAN)
    assert [(x.semester, x.label, x.credits) for x in lines][:3] == [
        (1, "Matematika I.", 7),
        (1, "Informačné technológie v inteligentných podnikoch I.", 3),  # joined from two rows
        (1, "Telovýchovné aktivity", 1),
    ]
    assert ("Výberový predmet 1", 4) in [(x.label, x.credits) for x in lines]
    assert totals == {1: 11, 2: 21}
    assert total == 32
    assert "Internet vecí" not in [x.label for x in lines]  # options are not plan lines


def test_plan_is_linked():
    plan, undecided = plans.link_plan("X", PLAN, [*OFFERINGS, LANGUAGE], DECISIONS)
    assert undecided == []
    assert [(s.kind, s.subject_code) for s in plan.slots] == [
        ("subject", "MAT"),
        ("subject", None),
        ("subject", "TVZ"),  # same name twice: the season decides
        ("free", None),
        ("choice", None),
        ("language", None),
        ("subject", "TVL"),
        ("subject", "BP"),
    ]


def test_missing_decisions_are_reported():
    _, undecided = plans.link_plan("X", PLAN, [*OFFERINGS, LANGUAGE], plans.Decisions())
    assert undecided == [
        "Informačné technológie v inteligentných podnikoch I.",
        "Povinne voliteľný predmet I",
    ]


def test_decision_with_unknown_code_fails():
    wrong = plans.Decisions(subjects={"Matematika I.": "TYPO"})
    with pytest.raises(ValueError, match="TYPO"):
        plans.link_plan("X", PLAN, [*OFFERINGS, LANGUAGE], wrong)


def test_check_plan_finds_wrong_credits():
    offers = [offering("MAT", "Matematika I", 6), *OFFERINGS[1:], LANGUAGE]
    plan, _ = plans.link_plan("X", PLAN, offers, DECISIONS)
    assert plans.check_plan(plan, offers) == ["X: 'Matematika I.': 7 credits, catalogue 6"]


def sheet(code: str, grades: str) -> str:
    return (
        f"INFORMAČNÝ LIST PREDMETU\nKód predmetu:\nKAI FHI/\n{code}\nNázov predmetu: N\n"
        "Podmieňujúce predmety: KŠ FHI/A/21-Štatistika\nPodmienky na absolvovanie predmetu:\n"
        f"Celkový počet hodnotených študentov: {grades}\nVyučujúci: N\n"
    )


def test_grades_and_prerequisites():
    text = sheet("IIA1/21", "10\nA FX\n90.0 10.0") + sheet("IIE/2470Z/24", "0\nA FX\n0.0 0.0")
    grades, prerequisites, unreadable = sheets.parse_sheets(text)
    assert [(g.subject_code, g.version, g.students, g.shares) for g in grades] == [
        ("IIA1", 2021, 10, {"A": 90.0, "FX": 10.0}),
        ("IIE/2470Z", 2024, 0, {}),  # some codes contain a slash
    ]
    assert prerequisites[0].requires == "KŠ FHI/A/21-Štatistika"
    assert unreadable == []


def test_grades_that_do_not_add_up_are_reported():
    _, _, unreadable = sheets.parse_sheets(sheet("IIA1/21", "10\nA FX\n50.0 10.0"))
    assert unreadable == ["IIA1"]


def test_languages_are_written_in_one_way():
    end = "na absolvovanie predmetu:\n{}\nPoznámky:\n"
    text = sheet("IIA1/21", "0\n") + end.format("English")
    text += sheet("IIA2/21", "0\n") + end.format("slovenský jazyk / anglický jazyk")
    assert sheets.parse_languages(text) == {"IIA1": "anglický", "IIA2": "slovenský, anglický"}


def test_profile_drops_footnotes_emails_and_careers():
    text = (
        "2. Profil absolventa a ciele vzdelávania4\nVie programovať.\n"
        "3 Rozumejú sa jazyky, v ktorých\nďalší riadok\n3\nPíšte na a.b@euba.sk teraz.\n"
        "3. Uplatniteľnosť\nIng. Meno Priezvisko\n4. Štruktúra a obsah\n"
        "8. Požadované schopnosti a predpoklady uchádzača\nMaturita.\n9. Spätná väzba\n"
    )
    profile = profiles.parse_profile("X", text)
    assert "Vie programovať." in profile.graduate
    assert "Priezvisko" not in profile.graduate
    assert "@" not in profile.graduate and "Rozumejú" not in profile.graduate
    assert profile.admission == "Maturita."


def test_subject_rows_are_merged():
    rows = [
        {"code": "A", "name": "Dlhý názov", "goal": ""},
        {"code": "A", "name": "Názov", "goal": "Cieľ"},
        {"code": "A", "name": "Názov ", "goal": None},
    ]
    subject = catalogue.to_subject(rows)
    assert (subject.name, subject.goal) == ("Názov", "Cieľ")


def test_html_error_page_is_not_a_pdf():
    assert not looks_valid(b"<!doctype html>", "pdf")
    assert looks_valid(b"%PDF-1.7", "pdf")
    assert looks_valid(b"\xef\xbb\xbf[{}]", "json")
