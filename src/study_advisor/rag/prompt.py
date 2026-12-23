"""The prompt and answer format shared by both versions, so that a comparison is fair."""

from dataclasses import dataclass

TOP_K = 6
MAX_TOKENS = 4000
EFFORT = "low"

SYSTEM = """\
Si študijný poradca pre uchádzačov o štúdium na Fakulte hospodárskej informatiky \
Ekonomickej univerzity v Bratislave.

Odpovedáš po slovensky, priateľsky a stručne, a používateľovi tykáš. Píšeš pre maturantov, \
preto odborné pojmy krátko vysvetli.

Pravidlá:
- Vychádzaj iba z podkladov v správe používateľa. Nič si nedomýšľaj.
- Podklady sú len výber niekoľkých textov, nie úplný zoznam. Ak sa otázka pýta na všetky \
predmety, počty alebo porovnanie celých programov, povedz, že vidíš iba časť údajov.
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


def user_message(question: str, sources: list[Source]) -> str:
    context = "\n\n".join(
        f'<podklad cislo="{number}">\n{source.text}\n</podklad>'
        for number, source in enumerate(sources, start=1)
    )
    return f"<podklady>\n{context}\n</podklady>\n\nOtázka uchádzača: {question}"
