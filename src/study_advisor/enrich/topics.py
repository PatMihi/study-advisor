"""The topics every subject is scored for. Each topic is its own question, not a box to pick."""

import hashlib
from collections.abc import Mapping

LEVELS = [
    "Not at all",
    "A little: used as a tool or mentioned, but students do not come here to learn it",
    "An important part of the subject, next to something else",
    "A main topic: students take the subject to learn this",
]

TOPICS = {  # Slovak name, used everywhere: (key for the models, what belongs there)
    "matematika": (
        "mathematics",
        "Mathematics: students calculate, derive or prove. Includes calculus, algebra, "
        "probability theory, optimisation, operations research, game theory and actuarial "
        "calculations. Slovak 'optimálne programovanie' is optimisation, so it belongs here.",
    ),
    "štatistika a dáta": (
        "statistics_and_data",
        "Statistics and data: statistical methods, econometrics, forecasting, simulation, data "
        "analysis, data mining, learning from data. Pure probability theory is 'a little'.",
    ),
    "programovanie a IT": (
        "programming_and_it",
        "Programming and IT: writing code, algorithms, databases, networks, information systems, "
        "security. Using ready software only as a tool is 'a little'. Mathematical 'optimálne "
        "programovanie' does not count.",
    ),
    "umelá inteligencia": (
        "artificial_intelligence",
        "Artificial intelligence: machine learning, neural networks, expert systems, language "
        "models. Ordinary statistical or economic models do not count.",
    ),
    "ekonómia a manažment": (
        "economics_and_management",
        "Economics and management: how companies, markets or the economy work and how to run them. "
        "Accounting, statistics, IT, finance or insurance do not count only because they are used "
        "in companies.",
    ),
    "účtovníctvo a dane": (
        "accounting_and_taxes",
        "Accounting and taxes: bookkeeping, financial statements, auditing, taxes. A tax or "
        "an account mentioned in another subject does not count.",
    ),
    "financie a poistenie": (
        "finance_and_insurance",
        "Finance and insurance: money over time, investments, loans, financial risk, insurance.",
    ),
    "cudzie jazyky": (
        "foreign_languages",
        "Learning a foreign language: grammar, vocabulary, conversation, writing. A subject about "
        "something else that is only taught in English does not count.",
    ),
}

CONTENT_CHARS = 5000
TEXTS = ("goal", "outcomes", "outline", "syllabus")
PLACEMENT = "Odborná prax"
NOT_LESSONS = (PLACEMENT, "Seminár k ", "Štátna skúška", "Záverečná práca")


def is_lesson(subject: Mapping) -> bool:
    """False for placements, thesis seminars, theses and state exams.

    Their descriptions name everything the programme teaches, but they teach nothing new. The 70
    credits of placements in one programme would otherwise count as statistics and accounting.
    """
    return not subject["name"].startswith(NOT_LESSONS) and any(subject[part] for part in TEXTS)


def subject_text(subject: Mapping) -> str:
    """What the models see. Literature, grades and programmes would only distract them."""
    parts = [f"Predmet: {subject['name']}"]
    for title, value in (
        ("Cieľ", subject["goal"]),
        ("Výsledky vzdelávania", subject["outcomes"]),
        ("Osnova", subject["outline"] or subject["syllabus"]),
    ):
        if value:
            parts.append(f"{title}: {' '.join(value.split())}")
    return "\n".join(parts)[:CONTENT_CHARS]


def text_id(text: str) -> str:
    """Changes when the text or the topics change, so only those subjects are scored again."""
    return hashlib.sha256(f"{LEVELS}{TOPICS}{text}".encode()).hexdigest()[:12]
