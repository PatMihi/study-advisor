"""Run every cleaning step and collect anything a person should look at."""

from pathlib import Path

from study_advisor import config
from study_advisor.enrich import tags
from study_advisor.ingest import catalogue, db, faculty, pdf_text, plans, profiles, report, sheets


def collect(folder: Path) -> tuple[db.Dataset, list[str]]:
    """Return the clean data and a list of problems."""
    problems: list[str] = []
    subjects, offerings, teachers = catalogue.load_subjects(folder / "subjects.json")
    data = db.Dataset(
        programmes=catalogue.load_programmes(folder / "programmes.json"),
        subjects=subjects,
        offerings=offerings,
        teachers=teachers,
    )
    decisions = plans.load_decisions(config.PLAN_DECISIONS)
    none = plans.Decisions()

    # The same subject appears in the sheets of several programmes, with the same statistics.
    grades, prerequisites = {}, {}
    for code, text in pdf_text.read_folder(folder / "sheets").items():
        found_grades, found_prerequisites, unreadable = sheets.parse_sheets(text)
        problems += [f"{code}: grades could not be read for {item}" for item in unreadable]
        data.languages |= sheets.parse_languages(text)
        for stats in found_grades:
            key = (stats.subject_code, stats.version)
            if grades.setdefault(key, stats) != stats:
                problems.append(f"{code}: different grades for {key} than in another programme")
        prerequisites |= {(p.subject_code, p.requires): p for p in found_prerequisites}
    data.grades, data.prerequisites = list(grades.values()), list(prerequisites.values())

    for code, text in pdf_text.read_folder(folder / "profiles").items():
        profile = profiles.parse_profile(code, text, decisions.get(code, none).profile_note)
        problems += [
            f"{code}: section '{part}' is empty"
            for part in ("graduate", "admission")
            if not getattr(profile, part)
        ]
        data.profiles.append(profile)

    for code, text in pdf_text.read_folder(folder / "plans").items():
        offered = [o for o in offerings if o.programme_code == code]
        plan, undecided = plans.link_plan(code, text, offered, decisions.get(code, none))
        problems += [f"{code}: plan line '{label}' needs a decision" for label in undecided]
        problems += plans.check_plan(plan, offered)
        data.plans.append(plan)

    data.info, data.deadlines = faculty.load(config.FACULTY_INFO)
    problems += faculty.check(data.info, data.deadlines, data.programmes)

    data.topics = tags.load()
    if missing := [s.code for s in subjects if tags.outdated(s.model_dump(), data.topics)]:
        problems.append(
            f"{len(missing)} subjects have no topic scores for their current text: run "
            "`study-advisor tag` and build again"
        )
    return data, problems


def run(folder: Path) -> list[str]:
    data, problems = collect(folder)
    db.build(data, config.DB_PATH)
    text = report.render(data, problems, folder.name)
    config.REPORT_PATH.write_text(text, encoding="utf-8")
    return problems
