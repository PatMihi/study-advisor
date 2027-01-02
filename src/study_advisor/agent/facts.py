"""Exact facts from the database, written as texts for the agent.

Search finds texts that are similar to a question. It cannot count, compare or list everything.
These functions can, because they are ordinary SQL: the same question always gets the same answer.
"""

import json
import sqlite3
import unicodedata
from collections.abc import Sequence
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime
from difflib import get_close_matches
from functools import lru_cache
from textwrap import shorten
from zoneinfo import ZoneInfo

from study_advisor import config
from study_advisor.enrich.tags import IMPORTANT, MAIN
from study_advisor.ingest.faculty import REPLACES
from study_advisor.rag import documents
from study_advisor.rag.prompt import Source

MAX_SUBJECTS = 6
FULL_TEXTS = 3  # different contents given at once; for others the model has to ask again
SHORT_TEXT = 450  # characters of a description, when many subjects are described at once
OPTIONAL = {"choice": "Povinne voliteľné", "elective": "Výberové"}
HARDEST = 5
THESIS_SEMINAR = "Seminár k "  # bakalárskej, diplomovej or záverečnej práci
FEW_STUDENTS = 30  # a failure rate of a smaller group says little

LEVELS = {"bakalársky": "bakalársky", "inžiniersky": "inžiniersky / magisterský"}
ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv"}
COMPLETION = {"S": "skúška", "P": "priebežné hodnotenie", "Z": "zápočet", "SS": "štátna skúška"}


def plain(text: str) -> str:
    """Lower case without accents, so that "statistika" also finds "Štatistika"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).strip()


def _key(name: str) -> str:
    """For comparing names of subjects: "matematika 2" is the same as "Matematika II"."""
    return " ".join(ROMAN.get(word, word) for word in plain(name).replace(".", " ").split())


def _numbers(key: str) -> list[str]:
    return [word for word in key.split() if word in ROMAN.values()]


def _unnumbered(key: str) -> str:
    return " ".join(word for word in key.split() if word not in ROMAN.values())


def _connect() -> closing[sqlite3.Connection]:
    db = sqlite3.connect(f"{config.DB_PATH.as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


@lru_cache
def _documents() -> dict[str, documents.Document]:
    return {document.id: document for document in documents.load_documents(config.DB_PATH)}


def _source(id: str, title: str, code: str, url: str, lines: Sequence[str]) -> Source:
    return Source(id=id, title=title, code=code, url=url, text="\n".join(lines), score=1.0)


def _programme_source(row: sqlite3.Row, part: str, title: str, lines: Sequence[str]) -> Source:
    heading = f"Študijný program: {row['name']} ({row['level']}, {row['form']})"
    return _source(
        f"programme/{row['code']}/{part}",
        f"{row['name']} ({row['level']}) – {title}",
        row["code"],
        row["url"],
        [heading, *lines],
    )


@lru_cache
def programme_list() -> Source:
    """All programmes. Short enough to be part of the agent's instructions."""
    document = _documents()["faculty/programmes"]
    with _connect() as db:
        rows = db.execute("SELECT code, name, level, form FROM programme ORDER BY level, name")
        codes = [f"{r['code']} = {r['name']} ({r['level']}, {r['form']})" for r in rows]
    return _source(
        document.id,
        document.metadata["title"],
        document.metadata["code"],
        document.metadata["url"],
        [document.text, "Kódy programov:", *codes],
    )


def programme(code: str, part: str) -> Source | None:
    """One programme: its plan, optional subjects, graduates or admission. None without a text."""
    with _connect() as db:
        row = db.execute("SELECT * FROM programme WHERE code = ?", (code,)).fetchone()
        if not row:
            return None
        if part == "options":
            lines = _described_options(db, code)
            return _programme_source(row, part, "Predmety na výber", lines) if lines else None
        if part == "overview":
            if document := _documents().get(f"programme/{code}/overview"):
                return _programme_source(row, part, "Prehľad programu", [document.text])
            # Doctoral programmes have no study plan, only a list of subjects.
            names = db.execute(
                "SELECT DISTINCT name FROM programme_subject WHERE programme_code = ?"
                " ORDER BY name",
                (code,),
            )
            lines = ["Študijný plán nie je k dispozícii. Predmety v katalógu:"]
            return _programme_source(
                row, part, "Predmety", [*lines, ", ".join(n["name"] for n in names)]
            )
    if not row[part]:
        return _newer_text(row, part)
    note = row["profile_note"] if part == "graduate" else None
    lines = [f"Upozornenie: {note}"] if note else []
    return _programme_source(row, part, documents.SECTIONS[part], [*lines, row[part]])


def today() -> date:
    """In Slovakia: the online server runs in another time zone."""
    return datetime.now(ZoneInfo("Europe/Bratislava")).date()


def _day(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.day}. {day.month}. {day.year}"


def _deadline(row: sqlite3.Row, now: date) -> str:
    """Compares with today here, because models make mistakes when they count days."""
    start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
    when = _day(row["start"]) + (f" až {_day(row['end'])}" if end != start else "")
    if now > end:
        status = "UŽ UPLYNULO, termín pre ďalší rok zatiaľ nie je známy"
    elif now < start:
        status = f"ešte len bude, dní do začiatku: {(start - now).days}"
    else:
        status = f"práve prebieha, dní do konca: {(end - now).days}"
    return f"- {row['event']}: {when} (akademický rok {row['academic_year']}; {status})"


def _info_rows(
    db: sqlite3.Connection, table: str, topic: str, level: str | None, code: str | None = None
) -> list[sqlite3.Row]:
    """Rows of a topic. Those for another level or another programme are left out."""
    rows = db.execute(f"SELECT * FROM {table} WHERE topic = ? ORDER BY rowid", (topic,)).fetchall()

    def fits(row: sqlite3.Row, column: str, wanted: str | None) -> bool:
        values = json.loads(row[column])
        return not values or not wanted or wanted in values

    return [
        row
        for row in rows
        if fits(row, "levels", level) and (table == "deadline" or fits(row, "programmes", code))
    ]


def _deadline_lines(rows: list[sqlite3.Row]) -> list[str]:
    now = today()
    return [f"Termíny (dnes je {_day(now.isoformat())}):", *[_deadline(row, now) for row in rows]]


def _newer_text(programme: sqlite3.Row, part: str) -> Source | None:
    """Admission or graduates of a programme from the faculty's newer documents."""
    with _connect() as db:
        level, code = programme["level"], programme["code"]
        texts = _info_rows(db, "info", REPLACES[part], level, code)
        if part == "graduate":
            texts = [row for row in texts if json.loads(row["programmes"])]
        deadlines = _info_rows(db, "deadline", REPLACES[part], level)
    if not texts or level not in LEVELS.values():
        return None
    lines = [documents.info_text(row) for row in texts]
    if deadlines:
        lines += _deadline_lines(deadlines)
    source = _programme_source(programme, part, documents.SECTIONS[part], lines)
    main = next((row for row in texts if json.loads(row["levels"])), texts[0])
    return replace(source, url=main["url"])


def faculty_info(topic: str, level: str | None = None) -> list[Source]:
    """All texts about a topic and its dates. There are few, so nothing has to be searched."""
    level = LEVELS[level] if level else None
    with _connect() as db:
        texts = _info_rows(db, "info", topic, level)
        deadlines = _info_rows(db, "deadline", topic, level)
    sources = [
        _source(f"info/{r['id']}", r["title"], r["id"], r["url"], [documents.info_text(r)])
        for r in texts
    ]
    if deadlines:
        id = f"terminy_{plain(topic)}"
        sources.append(
            _source(
                f"info/{id}",
                f"Termíny: {topic}",
                id,
                deadlines[0]["url"],
                _deadline_lines(deadlines),
            )
        )
    return sources


def _described_options(db: sqlite3.Connection, programme_code: str) -> list[str]:
    """Optional subjects by group, each with the beginning of its description."""
    rows = db.execute(
        """SELECT ps.block, ps.kind, ps.credits, s.* FROM programme_subject ps
           JOIN subject s ON s.code = ps.subject_code
           WHERE ps.programme_code = ? AND ps.kind != 'compulsory'
           ORDER BY ps.kind, ps.block, s.name""",
        (programme_code,),
    ).fetchall()
    if not rows:
        return []
    lines = ["Iba predmety na výber. Povinné predmety tu nie sú, tie má prehľad (overview)."]
    for kind, title in (("choice", "Povinne voliteľné"), ("free", "Výberové")):
        slots = db.execute(
            "SELECT semester, credits FROM plan_slot WHERE programme_code = ? AND kind = ?"
            " ORDER BY position",
            (programme_code, kind),
        ).fetchall()
        if slots:
            places = ", ".join(f"{s['semester']}. semester ({s['credits']} kr.)" for s in slots)
            lines.append(f"{title} predmety, ktoré si študent má vybrať: {len(slots)}, {places}")
    group, described = None, {}
    for row in rows:
        if (row["kind"], row["block"]) != group:
            group = row["kind"], row["block"]
            lines.append(f"{OPTIONAL[row['kind']]} predmety, skupina {row['block']}:")
        text = " ".join((row["outline"] or row["syllabus"] or row["outcomes"] or "").split())
        if text in described:  # mostly the same subject taught in English
            short = f"rovnaký obsah ako {described[text]}"
        elif text:
            described[text] = row["name"]
            short = shorten(text, SHORT_TEXT, placeholder=" …")
        else:
            short = "opis nie je"
        lines.append(f"- {row['name']} ({row['code']}, {row['credits']} kr.): {short}")
    lines.append("Opisy sú skrátené. Celý obsah, semester a známky zistíš cez get_subject.")
    return lines


def _matching_codes(db: sqlite3.Connection, name: str) -> list[str]:
    names: dict[str, set[str]] = {}
    for row in db.execute("SELECT code, name FROM subject"):
        names.setdefault(_key(row["name"]), set()).add(row["code"])
        names.setdefault(_key(row["code"]), set()).add(row["code"])
    wanted = _key(name)
    if not wanted:
        return []
    if wanted in names:
        found = [wanted]
    elif not (found := [n for n in names if set(wanted.split()) <= set(n.split())]):
        # A typing mistake is fine, but part I must never stand in for part II. Without a number
        # all parts are meant.
        closest = get_close_matches(_unnumbered(wanted), map(_unnumbered, names), n=1, cutoff=0.8)
        found = [
            n for n in names if _unnumbered(n) in closest and _numbers(wanted) in ([], _numbers(n))
        ]
    return sorted({code for n in found for code in names[n]})


def subjects(name: str, programme_code: str | None = None) -> list[Source]:
    """Every version of a subject. Several programmes have their own, with other credits."""
    with _connect() as db:
        codes = _matching_codes(db, name)
        offerings = {code: documents.offerings(db, code) for code in codes}
        if programme_code:
            in_programme = [
                code
                for code in codes
                if any(o["programme_code"] == programme_code for o in offerings[code])
            ]
            codes = in_programme or codes
        shown: dict[tuple, str] = {}  # content -> the version it was shown with
        return [_subject(db, code, offerings[code], shown) for code in codes[:MAX_SUBJECTS]]


def _subject(
    db: sqlite3.Connection, code: str, offerings: list[sqlite3.Row], shown: dict[tuple, str]
) -> Source:
    """Versions mostly share their content, so it is given once and then referred to."""
    subject = db.execute("SELECT * FROM subject WHERE code = ?", (code,)).fetchone()
    grades = documents.latest_grades(db, code)
    content = (subject["outcomes"], subject["outline"] or subject["syllabus"])
    if content in shown:
        lines = [documents.subject_facts(subject, offerings, grades)]
        lines.append(f"Obsah je rovnaký ako pri verzii {shown[content]}.")
    elif len(shown) < FULL_TEXTS:
        lines = [documents.subject_text(subject, offerings, grades)]
        if any(content):
            shown[content] = code
    else:
        lines = [documents.subject_facts(subject, offerings, grades)]
        lines.append(f"Obsah tu nie je uvedený. Zistíš ho cez get_subject s názvom {code}.")
    endings = sorted({COMPLETION[c] for o in offerings if (c := o["completion"]) in COMPLETION})
    if endings:
        lines.append(f"Ukončenie: {', '.join(endings)}")
    if subject["completion_conditions"]:
        lines.append(f"Podmienky absolvovania: {subject['completion_conditions']}")
    for title, column, table in (
        ("Vyučujúci", "teacher", "subject_teacher"),
        ("Treba najprv absolvovať", "requires", "prerequisite"),
    ):
        rows = db.execute(f"SELECT {column} FROM {table} WHERE subject_code = ?", (code,))
        if values := [row[0] for row in rows]:
            lines.append(f"{title}: {', '.join(values)}")
    return _source(f"subject/{code}", subject["name"], code, subject["url"], lines)


def _name_words(teacher: str) -> list[str]:
    """ "Ing. Silvia Komara, PhD." -> ["silvia", "komara"]: titles have a dot or follow a comma."""
    return [plain(word) for word in teacher.split(",")[0].split() if not word.endswith(".")]


def find_teachers(name: str) -> tuple[list[str], bool]:
    """Full names of matching teachers, and whether the name really matches or is only similar."""
    with _connect() as db:
        rows = db.execute("SELECT DISTINCT teacher FROM subject_teacher ORDER BY teacher")
        words = {teacher: _name_words(teacher) for (teacher,) in rows}
    titles = {
        title
        for teacher, kept in words.items()
        for word in teacher.split()
        if (title := plain(word).strip(".,")) not in kept
    }
    wanted = [w for w in plain(name).replace(",", " ").replace(".", " ").split() if w not in titles]
    if not wanted:
        return [], False
    if exact := [teacher for teacher, kept in words.items() if set(wanted) <= set(kept)]:
        return exact, True

    def similar(word: str, others: Sequence[str]) -> bool:
        return bool(get_close_matches(word, others, n=1, cutoff=0.8))

    # A typing mistake or another case of the name, as in "u Komary". Then the surname alone.
    found = [t for t, kept in words.items() if all(similar(word, kept) for word in wanted)]
    return found or [t for t, kept in words.items() if similar(wanted[-1], kept[-1:])], False


def taught_by(teacher: str) -> list[Source]:
    """Every subject that names this teacher. Versions for other programmes are separate.

    Almost everybody supervises theses, and those seminars would hide the real subjects. They are
    put together into one last source.
    """
    with _connect() as db:
        rows = db.execute(
            """SELECT s.* FROM subject s JOIN subject_teacher t ON t.subject_code = s.code
               WHERE t.teacher = ? ORDER BY s.name, s.code""",
            (teacher,),
        ).fetchall()
        seminars = [row for row in rows if row["name"].startswith(THESIS_SEMINAR)]
        sources = [
            _source(
                f"subject/{row['code']}",
                row["name"],
                row["code"],
                row["url"],
                [
                    documents.subject_facts(row, documents.offerings(db, row["code"])),
                    f"Medzi vyučujúcimi je: {teacher}",
                ],
            )
            for row in rows
            if row not in seminars
        ]
    if seminars:
        name = "_".join(_name_words(teacher))
        names = ", ".join(dict.fromkeys(row["name"] for row in seminars))
        text = (
            f"{teacher} vedie aj semináre k záverečným prácam: {names}. V odpovedi ich spomeň "
            "spolu jednou vetou a nedávaj ich do zoznamu predmetov."
        )
        title = "Semináre k záverečným prácam"
        sources.append(_source(f"seminars/{name}", title, name, seminars[0]["url"], [text]))
    return sources


def _programmes_with_plan(db: sqlite3.Connection, level: str | None) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT * FROM programme WHERE plan_credits IS NOT NULL AND level = COALESCE(?, level)"
        " ORDER BY code",
        (LEVELS[level] if level else None,),
    ).fetchall()


def compare(words: Sequence[str], level: str | None = None) -> list[Source]:
    """Credits for compulsory subjects whose name contains any of the words, most first."""
    stems = [plain(word) for word in words if plain(word)]

    def matches(*names: str | None) -> bool:
        return any(stem in plain(name) for name in names if name for stem in stems)

    results = []
    with _connect() as db:
        for row in _programmes_with_plan(db, level):
            slots = db.execute(
                """SELECT ps.label, ps.credits, s.name FROM plan_slot ps
                   LEFT JOIN subject s ON s.code = ps.subject_code
                   WHERE ps.programme_code = ? AND ps.kind = 'subject' ORDER BY ps.position""",
                (row["code"],),
            ).fetchall()
            found = [s for s in slots if matches(s["label"], s["name"])]
            options = db.execute(
                "SELECT DISTINCT name FROM programme_subject"
                " WHERE programme_code = ? AND kind != 'compulsory' ORDER BY name",
                (row["code"],),
            ).fetchall()
            chosen = [o["name"] for o in options if matches(o["name"])]
            credits = sum(s["credits"] for s in found)
            names = [f"{s['name'] or s['label']} ({s['credits']})" for s in found]
            lines = [
                f"Povinné predmety, ktoré majú v názve {' / '.join(words)}: spolu {credits} z "
                f"{row['plan_credits']} kreditov ({credits / row['plan_credits']:.0%})",
                f"Sú to: {', '.join(names) or 'žiadne'}",
                f"Na výber navyše: {', '.join(chosen) or 'žiadne'}",
            ]
            results.append(
                (credits, _programme_source(row, "compare", "Porovnanie predmetov", lines))
            )
    return [source for _, source in sorted(results, key=lambda r: r[0], reverse=True)]


def compare_topics(topics: Sequence[str], level: str | None = None) -> list[Source]:
    """Credits for compulsory subjects in which any of the topics is important, most first."""
    marks = ", ".join("?" * len(topics))
    title = " alebo ".join(topics)
    results = []
    with _connect() as db:
        for row in _programmes_with_plan(db, level):
            slots = db.execute(
                f"""SELECT ps.label, ps.credits, ps.kind, MAX(t.score) AS score FROM plan_slot ps
                    LEFT JOIN subject_topic t
                    ON t.subject_code = ps.subject_code AND t.topic IN ({marks})
                    WHERE ps.programme_code = ? GROUP BY ps.position ORDER BY ps.position""",
                (*topics, row["code"]),
            ).fetchall()
            languages = "cudzie jazyky" in topics
            main = [
                s
                for s in slots
                if (s["score"] or 0) >= MAIN or (languages and s["kind"] == "language")
            ]
            partly = [s for s in slots if IMPORTANT <= (s["score"] or 0) < MAIN]
            options = db.execute(
                f"""SELECT DISTINCT ps.name FROM programme_subject ps
                    JOIN subject_topic t ON t.subject_code = ps.subject_code
                    WHERE ps.programme_code = ? AND ps.kind != 'compulsory'
                    AND t.topic IN ({marks}) AND t.score >= ? ORDER BY ps.name""",
                (row["code"], *topics, IMPORTANT),
            ).fetchall()
            credits = sum(s["credits"] for s in main + partly)
            free = sum(s["credits"] for s in slots if s["kind"] in ("choice", "free"))
            lines = [
                f"Povinné predmety, v ktorých je dôležitá téma {title}: spolu {credits} z "
                f"{row['plan_credits']} kreditov ({credits / row['plan_credits']:.0%})",
                f"Je hlavnou témou: {_with_credits(main)}",
                f"Je dôležitou časťou: {_with_credits(partly)}",
                f"Na výber ({free} kreditov si študent volí): "
                f"{', '.join(o['name'] for o in options) or 'žiadne'}",
                "Zaradenie do tém je odhad podľa opisu predmetu.",
            ]
            results.append(
                (credits, _programme_source(row, "compare", "Porovnanie predmetov", lines))
            )
    return [source for _, source in sorted(results, key=lambda r: r[0], reverse=True)]


def _with_credits(slots: list[sqlite3.Row]) -> str:
    return ", ".join(f"{s['label']} ({s['credits']})" for s in slots) or "žiadne"


def subjects_in_english(level: str | None = None) -> list[Source]:
    """Subjects taught in English, except lessons of English itself. One source per subject."""
    with _connect() as db:
        rows = db.execute(
            """SELECT s.* FROM subject s WHERE s.language = 'anglický' AND NOT EXISTS
                   (SELECT 1 FROM subject_topic t WHERE t.subject_code = s.code
                    AND t.topic = 'cudzie jazyky' AND t.score >= ?)
               ORDER BY s.name""",
            (IMPORTANT,),
        ).fetchall()
        sources = []
        for row in rows:
            offered = documents.offerings(db, row["code"])
            if level and all(o["level"] != LEVELS[level] for o in offered):
                continue
            text = documents.subject_facts(row, offered)
            sources.append(
                _source(f"subject/{row['code']}", row["name"], row["code"], row["url"], [text])
            )
        return sources


def failure_rates(programme_code: str | None = None, level: str | None = None) -> list[Source]:
    """The compulsory subjects that most students fail, for one programme or for all."""
    results = []
    with _connect() as db:
        for row in _programmes_with_plan(db, level):
            if programme_code and row["code"] != programme_code:
                continue
            rates = []
            for slot in db.execute(
                "SELECT DISTINCT subject_code, label FROM plan_slot"
                " WHERE programme_code = ? AND kind = 'subject' AND subject_code IS NOT NULL",
                (row["code"],),
            ):
                grades = documents.latest_grades(db, slot["subject_code"])
                shares = json.loads(grades["shares"]) if grades else {}
                if "FX" in shares and grades["students"] >= FEW_STUDENTS:
                    rates.append((shares["FX"], slot["label"]))
            if not rates:
                continue
            rates.sort(reverse=True)
            hardest = ", ".join(f"{name} {share:.0f} %" for share, name in rates[:HARDEST])
            lines = [
                f"Povinné predmety s najvyšším podielom neúspešných študentov (FX): {hardest}",
                "Koľko študentov nedokončí celý program, v údajoch nie je, preto z nich "
                "neurčuj najťažší program.",
            ]
            results.append(_programme_source(row, "results", "Výsledky študentov", lines))
    return results
