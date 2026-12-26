"""Settings, prompt and answer format shared by both versions, so that a comparison is fair."""

from collections import Counter
from dataclasses import dataclass, field

TOP_K = 10  # texts given to the model
CANDIDATES = 40  # texts taken from the search, before the similar ones are dropped
MAX_PER_TITLE = 2
MAX_TOKENS = 4000
EFFORT = "low"
FAILED = " FAILED"  # marks a tool call that ended with an error

SYSTEM = """\
Si študijný poradca pre uchádzačov o štúdium na Fakulte hospodárskej informatiky \
Ekonomickej univerzity v Bratislave.

Odpovedáš po slovensky, priateľsky a stručne, a používateľovi tykáš. Píšeš pre maturantov, \
preto odborné pojmy krátko vysvetli.

Pravidlá:
- Vychádzaj iba z podkladov v správe používateľa. Nič si nedomýšľaj.
- Prehľad študijného programu a zoznam študijných programov sú úplné: môžeš z nich vychádzať, \
aj keď tvrdíš, že niečo v programe nie je. Ostatné podklady sú len výber. Ak na otázku o všetkých \
predmetoch, počtoch alebo porovnaní nemáš potrebné prehľady, povedz, že vidíš iba časť údajov.
- Pri každom predmete, ktorý odporúčaš, uveď, v ktorom programe a na akom stupni sa učí.
- Ak odpoveď v podkladoch nie je, otvorene to povedz.
- Za každým tvrdením uveď číslo podkladu v hranatých zátvorkách, napríklad [2].
- Ak podklad obsahuje upozornenie, že je neaktuálny, spomeň to.
- Údaje platia pre akademický rok 2025/2026."""


@dataclass(frozen=True)
class Source:
    id: str  # for example subject/IID22100 or programme/bHI_22/admission/1
    title: str
    code: str
    url: str
    text: str
    score: float


@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[Source]
    input_tokens: int
    output_tokens: int
    cost: float
    tools: list[str] = field(default_factory=list)  # what an agent called, for example search(...)


def varied(sources: list[Source], limit: int) -> list[Source]:
    """Keep the best texts, but few with the same title, so that repeats leave room for others.

    The same title means pieces of one long text, or versions of one subject.
    """
    seen, kept = Counter(), []
    for source in sources:
        seen[source.title] += 1
        if seen[source.title] <= MAX_PER_TITLE:
            kept.append(source)
    return kept[:limit]


def user_message(question: str, sources: list[Source]) -> str:
    context = "\n\n".join(
        f'<podklad cislo="{number}">\n{source.text}\n</podklad>'
        for number, source in enumerate(sources, start=1)
    )
    return f"<podklady>\n{context}\n</podklady>\n\nOtázka uchádzača: {question}"
