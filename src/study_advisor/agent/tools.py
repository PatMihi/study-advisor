"""The tools the agent may use. It reads the descriptions below and decides which to call.

Each tool returns two things: a text for the model, and the same sources as objects for our code
(LangChain calls them the "artifact"), which end up in the list of sources under the answer. They
are plain dictionaries, because the memory of the conversation can store only simple types.
"""

from dataclasses import asdict
from typing import Literal

from langchain_core.tools import tool

from study_advisor.agent import facts
from study_advisor.models import InfoTopic
from study_advisor.rag import with_langchain
from study_advisor.rag.prompt import Source

SEARCH_RESULTS = 6
MAX_TEACHERS = 4  # with more, for example for a first name alone, only their names are given

Level = Literal["bakalársky", "inžiniersky"]
Topic = Literal[
    "matematika",
    "štatistika a dáta",
    "programovanie a IT",
    "umelá inteligencia",
    "ekonómia a manažment",
    "účtovníctvo a dane",
    "financie a poistenie",
    "cudzie jazyky",
]
Part = Literal["overview", "options", "graduate", "admission"]
Result = tuple[str, list[dict]]


def label(source: Source) -> str:
    """How the model cites a source: IIA21130 or bHI_22/overview. It stays the same all chat."""
    return source.id.split("/", 1)[1]


def render(sources: list[Source]) -> str:
    return "\n\n".join(
        f'<podklad oznacenie="{label(source)}">\n{source.text}\n</podklad>' for source in sources
    )


def _result(sources: list[Source], nothing: str) -> Result:
    return (render(sources) or nothing), [asdict(source) for source in sources]


@tool(response_format="content_and_artifact", parse_docstring=True)
def search(query: str, level: Level | None = None) -> Result:
    """Search subjects and programme descriptions by meaning. Use it for topics and interests.

    Returns only the most similar texts, so it cannot prove that something does not exist
    elsewhere, count, or compare whole programmes.

    Args:
        query: What to look for, in Slovak, for example "kybernetická bezpečnosť".
        level: Only texts about this level of study. Leave out to search all.
    """
    found = with_langchain.retrieve(query, SEARCH_RESULTS, facts.LEVELS[level] if level else None)
    return _result(found, "Nič sa nenašlo.")


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_subject(name: str, programme_code: str | None = None) -> Result:
    """Exact facts about one subject: programmes, credits, year, semester, content, all grades,
    failures, teachers.

    A subject can have several versions, one per programme, with different credits and results.
    All are returned unless programme_code is given.

    Args:
        name: Name or code of the subject, for example "Matematika II".
        programme_code: Only the version for this programme, for example "bHI_22".
    """
    return _result(
        facts.subjects(name, programme_code),
        "Predmet s takým názvom v databáze nie je. Skús nástroj search s témou predmetu.",
    )


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_programme(code: str, part: Part = "overview") -> Result:
    """Everything about one programme. The overview is complete, but has only names of subjects.

    Args:
        code: Code of the programme, for example "bHI_22".
        part: "overview" is the length and the study plan by semester, with all compulsory and
            optional subjects; use it for which subjects await a student,
            "options" what each optional subject teaches, without the compulsory ones; use it only
            for specialisations (zamerania) and for choosing optional subjects,
            "graduate" what graduates know and where they work, "admission" how to get in.
    """
    source = facts.programme(code, part)
    return _result(
        [source] if source else [], "Tento text k programu nie je k dispozícii, alebo je zlý kód."
    )


@tool(response_format="content_and_artifact", parse_docstring=True)
def compare_programmes(topics: list[Topic], level: Level | None = None) -> Result:
    """Compare how much of a topic each programme has, in credits, and which subjects have it.

    Use it for the most, the least or how much of something, and for all subjects of a topic. Every
    subject was sorted by its content, so the lists are complete.

    Args:
        topics: Usually one topic. With several, a subject counts when it has any of them.
        level: Only programmes of this level. Leave out to compare all.
    """
    if not topics:
        return _result([], "Zadaj aspoň jednu tému.")
    return _result(facts.compare_topics(topics, level), "Nič sa nenašlo.")


@tool(response_format="content_and_artifact", parse_docstring=True)
def compare_by_name(words: list[str], level: Level | None = None) -> Result:
    """Credits of compulsory subjects whose name contains some words, for each programme.

    Only for something narrower than the topics of compare_programmes, such as databases or taxes.

    Args:
        words: Beginnings of words, for example ["databáz", "SQL"] or ["daň", "dan"].
        level: Only programmes of this level. Leave out to compare all.
    """
    return _result(facts.compare(words, level), "Nič sa nenašlo.")


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_subjects_in_english(level: Level | None = None) -> Result:
    """All subjects taught in English. Lessons of the English language itself are not included.

    Args:
        level: Only subjects of this level. Leave out for all.
    """
    return _result(facts.subjects_in_english(level), "Taký predmet v databáze nie je.")


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_failure_rates(programme_code: str | None = None, level: Level | None = None) -> Result:
    """The compulsory subjects that students fail most often, for one programme or for each one.

    For the results of one known subject use get_subject.

    Args:
        programme_code: Only this programme, for example "bHI_22". Leave out for all.
        level: Only programmes of this level.
    """
    return _result(facts.failure_rates(programme_code, level), "Výsledky pre tento program nie sú.")


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_subjects_by_teacher(name: str) -> Result:
    """All subjects of one teacher. The list is complete and includes seminars for theses.

    For who teaches a known subject use get_subject.

    Args:
        name: Name of the teacher in the basic form (nominative), without titles, for example
            "Peter Procházka". The surname alone is enough.
    """
    teachers, exact = facts.find_teachers(name)
    if not teachers:
        return _result([], "Nikto s takým menom nie je uvedený ako vyučujúci žiadneho predmetu.")
    if len(teachers) > MAX_TEACHERS:
        return _result([], f"Takých vyučujúcich je viac, treba celé meno: {'; '.join(teachers)}")
    sources = {teacher: facts.taught_by(teacher) for teacher in teachers}
    lines = [] if exact else ["Presne také meno tu nie je. Podobné mená, over si, koho myslí:"]
    for teacher, found in sources.items():
        names = list(dict.fromkeys(s.title for s in found if s.id.startswith("subject/")))
        lines.append(f"{teacher}, počet predmetov {len(names)}: {', '.join(names) or 'žiadne'}")
    text, artifact = _result([source for found in sources.values() for source in found], "")
    lines.append(
        "Toto zhrnutie nemá označenie, cituj podklady jednotlivých predmetov. Povinne voliteľný "
        "a výberový predmet nie je to isté, preto ich nezamieňaj."
    )
    return "\n".join([*lines, "", text]), artifact


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_faculty_info(topic: InfoTopic, level: Level | None = None) -> Result:
    """Everything around studying that is not about subjects: dates, fees, rules, links.

    Args:
        topic: "prijímanie" is applications, dates, the entrance exam, fees and numbers of places,
            "ubytovanie" dormitories (internát, intrák): prices, who gets a place and when to ask,
            "štipendiá a školné" scholarships and tuition,
            "priebeh štúdia" credits needed for the next year, failed subjects, changing the
            programme, recognition of subjects, languages, Erasmus,
            "záver štúdia" state exams and theses,
            "prečo FHI" jobs and salaries of graduates, accreditations, certificates, internships,
            "profil absolventa" only some programmes; use get_programme instead.
        level: Only what concerns this level of study. Leave out for both.
    """
    return _result(facts.faculty_info(topic, level), "K tejto téme tu nič nie je.")


TOOLS = [
    search,
    get_subject,
    get_programme,
    compare_programmes,
    compare_by_name,
    get_subjects_in_english,
    get_failure_rates,
    get_subjects_by_teacher,
    get_faculty_info,
]
