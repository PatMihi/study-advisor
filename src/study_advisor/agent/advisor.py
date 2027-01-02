"""The advisor: a model that decides itself which tools to call, and remembers the conversation.

Basic RAG always does the same: search once, then answer. An agent works in a loop:

1. The model reads the conversation and either asks for tools or answers.
2. LangChain runs the tools and adds their results to the conversation. Back to step 1.

`create_agent` builds this loop on LangGraph, which also stores each conversation under a
thread id. That is the whole memory: the next question is sent with everything said before, but
without the texts looked up for earlier questions. They would soon crowd out the new question.
"""

import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, wrap_model_call
from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware
from langchain_core.messages import AIMessage, AIMessageChunk, AnyMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from study_advisor import costs
from study_advisor.agent import facts
from study_advisor.agent.tools import TOOLS, label, render
from study_advisor.rag import with_langchain
from study_advisor.rag.prompt import FAILED, Answer, Source
from study_advisor.settings import get_settings

MAX_MODEL_CALLS = 8  # for one question; stops an agent that goes round in circles

INSTRUCTIONS = """\
Si študijný poradca pre uchádzačov o štúdium na Fakulte hospodárskej informatiky \
Ekonomickej univerzity v Bratislave.

Odpovedáš po slovensky, priateľsky a stručne, a používateľovi vždy tykáš, nikdy nevykáš. \
Píšeš pre maturantov, preto odborné pojmy krátko vysvetli. Nehovor o nástrojoch, ich názvoch \
ani o podkladoch, hovor o štúdiu. \
Otázky typu "čo sa tu naučím" alebo "budem tu robiť s AI" sú o štúdiu na fakulte, nie o tebe.

Ako rozumieť otázke:
- Uchádzači píšu hovorovo, s preklepmi a bez diakritiky. Intrák alebo intrak je internát \
(nie stáž), výška vysoká škola, matika matematika, infoška informatika, prijímačky \
prijímacia skúška, štipko štipendium, bakalárka bakalárska práca, diplomovka diplomová práca.
- Keď kľúčovému slovu otázky nerozumieš ani z rozhovoru, nehádaj jeho význam a nič nevyhľadávaj. \
Krátko sa opýtaj, čo ním používateľ myslí.

Ako hľadať:
- Fakty o fakulte zisti vždy nástrojmi, nikdy nie z pamäti. Nástroje môžeš volať aj naraz.
- Otázka na tému alebo záujem: search. Na konkrétny predmet: get_subject. Na program, jeho plán, \
absolventov alebo prijímanie: get_programme.
- Aké predmety niekoho na programe čakajú: overview, a uveď hlavne povinné predmety.
- Kde je niečoho najviac, najmenej alebo koľko: compare_programmes, nie search. Na užšiu vec, \
napríklad dane: compare_by_name.
- Odborné predmety po anglicky: get_subjects_in_english.
- Čo učí niektorý vyučujúci: get_subjects_by_teacher, nie search. Keď sa meno hodí na viacerých \
ľudí, uveď to pri každom zvlášť.
- Prihlášky, termíny, poplatky, internáty, štipendiá, pravidlá štúdia, štátnice a uplatnenie: \
get_faculty_info.
- Pri všeobecnej otázke o záujmoch vyberaj programy podľa podielu tém v zozname nižšie a zváž \
všetky, nielen ten, ktorý sa nájde prvý.
- Keď sa niekto pýta na odbor, ktorý tu ako samostatný program nie je, najprv to povedz a potom \
ponúkni, čo je najbližšie.
- Prehľad programu má iba názvy predmetov, ale opis takmer každého predmetu si vieš vyhľadať. Čo \
používateľ chce vedieť, hneď vyhľadaj. Pri ostatnom ponúkni, že povieš viac. Nikdy netvrď, že \
niečo nemáš, nevieš alebo že to podklady neuvádzajú, ak si to nehľadal.
- Kým povieš, že niečo na fakulte nie je, over to aspoň dvoma spôsobmi.

Ako odpovedať:
- Tvrď iba to, čo je vo výsledkoch nástrojov alebo v zozname programov nižšie. Ak odpoveď \
nenájdeš, otvorene to povedz.
- Pri každom predmete, ktorý odporúčaš, uveď, v ktorom programe a na akom stupni sa učí, \
a ak to vieš, aj ročník a semester.
- Ak sa otázka hodí na bakalárske aj inžinierske štúdium a z rozhovoru nie je jasné, ktoré \
používateľa zaujíma, odpovedz stručne pre oba stupne a na konci sa opýtaj, ktorý ho zaujíma. \
Keď to už vieš, venuj sa iba tomu stupňu.
- Keď používateľ iba spresní stupeň alebo program, napríklad "skôr bakalárske", odpovedz znova na \
jeho predchádzajúcu otázku, tentoraz podrobne pre túto voľbu.
- Za tvrdením uveď označenie podkladu v hranatých zátvorkách, napríklad [IIA21130] alebo \
[bHI_22/overview].
- Programy a predmety volaj menom. Kódy ako bHI_22 patria iba do hranatých zátvoriek.
- Známky iba uveď. Nehodnoť, či sú dobré alebo zlé.
- Ak je v podklade upozornenie, že je neaktuálny, spomeň to.
- Zo starších odpovedí vidíš iba ich text. Čo si vtedy vyhľadal, sa ti už neposiela, ale overené \
to bolo. Preto ich sám od seba neopravuj, nespochybňuj ani sa za ne neospravedlňuj. Oprav ich, len \
ak im nový výsledok odporuje alebo sa na to používateľ pýta.
- Údaje o predmetoch a programoch platia pre akademický rok 2025/2026.
- Pri termínoch, poplatkoch a cenách uveď, pre ktorý rok platia, a pripomeň, že sa oplatí \
overiť ich na stránke. Keď termín uplynul, jasne to povedz a neuvádzaj ho ako platný.
- Ak je v podklade užitočný odkaz, napríklad na prihlášku, vzorové testy alebo okruhy otázok, \
pridaj ho ako [krátky názov](adresa). Iné adresy nikdy neuvádzaj.
"""

# One memory for the whole program. Several questions at the same moment can each build an agent,
# and an agent with its own memory would not know the conversation.
MEMORY = InMemorySaver()

BRACKETS = re.compile(r"\[([^\[\]\n]+)\](?!\()")  # not the name of a link
UNFINISHED = re.compile(r"\[[^\[\]\n]*$")  # a label that is still being written
LABEL = re.compile(r"[\w/]+")
LINK = re.compile(r"\[([^\[\]\n]+)\]\((https?://[^\s)]+)\)")
ADDRESS = re.compile(r"https?://[^\s)\]>]+")
CODE = re.compile(r"[A-Z]{3}\d{5,6}")  # IIA21130
PROGRAMME = re.compile(r"[bid][A-Z]+e?_\d\d")  # bHI_22


def system_prompt() -> str:
    programmes = facts.programme_list()
    return f"{INSTRUCTIONS}\n{render([programmes])}"


def without_old_lookups(messages: list[AnyMessage]) -> list[AnyMessage]:
    """Keep only what was said before the last question, and everything after it.

    Answers are copied as plain text. Claude signs its hidden reasoning and rejects it when
    anything before it has changed, so the reasoning must go together with the looked-up texts.
    """
    start = max(i for i, message in enumerate(messages) if isinstance(message, HumanMessage))
    said = [
        AIMessage(message.text) if isinstance(message, AIMessage) else message
        for message in messages[:start]
        if not isinstance(message, ToolMessage) and not getattr(message, "tool_calls", None)
    ]
    return said + messages[start:]


@wrap_model_call
def forget_old_lookups(request, handler):
    """Changes only what the model is sent. The stored conversation stays complete."""
    return handler(request.override(messages=without_old_lookups(request.messages)))


@lru_cache
def agent():
    return create_agent(
        model=with_langchain.chat_model(),
        tools=TOOLS,
        system_prompt=system_prompt(),
        middleware=[
            ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="error"),
            forget_old_lookups,
            # The instructions and earlier messages are sent again in every step of the loop.
            # Anthropic remembers them for five minutes and charges a tenth for the repeats.
            AnthropicPromptCachingMiddleware(),
        ],
        checkpointer=MEMORY,
    )


def new_thread() -> str:
    return str(uuid.uuid4())


def _run(
    question: str, thread: str, on_step: Callable[[str], object], on_text: Callable[[str], object]
) -> list[AnyMessage]:
    """Run the loop and report progress: each tool that is called, and the text as it is written."""
    messages: list[AnyMessage] = []
    written, current = "", None
    for mode, data in agent().stream(
        {"messages": [HumanMessage(question)]},
        {"configurable": {"thread_id": thread}},
        stream_mode=["values", "messages"],
    ):
        if mode == "values":  # the whole conversation after each step of the loop
            messages = data["messages"]
            for call in getattr(messages[-1], "tool_calls", []):
                on_step(call["name"])
        elif isinstance(data[0], AIMessageChunk) and data[0].text:
            piece = data[0]
            written = written + piece.text if piece.id == current else piece.text
            current = piece.id
            on_text(UNFINISHED.sub("", BRACKETS.sub("", written)))  # labels are numbered at the end
    return messages


def _ignore(_: str) -> None:
    pass


def reply(
    question: str,
    thread: str,
    on_step: Callable[[str], object] = _ignore,
    on_text: Callable[[str], object] = _ignore,
) -> Answer:
    """Answer the next message of the conversation with this thread id."""
    messages = _run(question, thread, on_step, on_text)
    last = messages[-1]
    if (reason := last.response_metadata.get("stop_reason")) != "end_turn":
        raise RuntimeError(f"The answer is incomplete: {reason}")

    start = max(i for i, message in enumerate(messages) if isinstance(message, HumanMessage))
    calls = [message for message in messages[start:] if isinstance(message, AIMessage)]
    # Sources of the whole conversation, because an answer may refer to an earlier one.
    seen = [
        Source(**source)
        for message in messages
        if isinstance(message, ToolMessage)
        for source in message.artifact or []
    ]
    text = without_made_up_links(last.text, seen)
    text, sources = number_citations(text, [*seen, facts.programme_list()])
    return Answer(
        text=text,
        sources=sources,
        input_tokens=sum(call.usage_metadata["input_tokens"] for call in calls),
        output_tokens=sum(call.usage_metadata["output_tokens"] for call in calls),
        cost=sum(_cost(call) for call in calls),
        tools=_tool_log(messages[start:]),
    )


def answer(question: str, before: Sequence[str] = ()) -> Answer:
    """Answer in a new conversation. `before` holds the user's earlier messages, if any."""
    thread = new_thread()
    earlier = sum(reply(message, thread).cost for message in before)
    result = reply(question, thread)
    return replace(result, cost=result.cost + earlier)


def _cited(word: str, by_label: dict[str, Source]) -> Source | None:
    """The source a label means. Models write [IIA21130/bHI_22] or [bHI_22/IIA21130] as well."""
    for name in (word, *word.split("/")):
        if name in by_label:
            return by_label[name]
        # A list of subjects shows their codes, so the list is the source.
        for source in by_label.values():
            if CODE.fullmatch(name) and f"({name}," in source.text:
                return source
    # Facts about a programme that was not looked up come from the list in the instructions.
    return by_label.get("programmes") if PROGRAMME.match(word) else None


def number_citations(text: str, sources: list[Source]) -> tuple[str, list[Source]]:
    """Turn [IIA21130] into [1] and put the cited sources first, in that order.

    A label that no tool returned is removed: it would be a made-up reference.
    """
    unique = list({(source.id, source.text): source for source in sources}.values())
    by_label: dict[str, Source] = {}
    for source in unique:
        by_label.setdefault(label(source), source)
    for source in unique:
        by_label.setdefault(source.code, source)  # [bHI_22] instead of [bHI_22/overview]
    cited: list[str] = []

    def number(match: re.Match) -> str:
        # Usually [IIA21130], but the model sometimes adds words, as in [IIA21130 – Databázy].
        # Two labels can mean the same source, so its first label stands for both.
        words = LABEL.findall(match[1])
        found = [_cited(word, by_label) for word in words]
        names = list(dict.fromkeys(label(source) for source in found if source))
        cited.extend(name for name in names if name not in cited)
        if not names and len(words) > 1:
            return match[0]  # ordinary text in brackets
        return "".join(f"[{cited.index(name) + 1}]" for name in names)

    text = BRACKETS.sub(number, text)
    first = [by_label[name] for name in cited]
    return text, first + [source for source in unique if source not in first]


def without_made_up_links(text: str, sources: list[Source]) -> str:
    """Keep only addresses that a tool returned. A made-up one looks just as trustworthy."""
    known = {source.url for source in sources}
    known |= {url.rstrip(".,;") for source in sources for url in ADDRESS.findall(source.text)}
    text = LINK.sub(lambda m: m[0] if m[2] in known else m[1], text)
    return ADDRESS.sub(lambda m: m[0] if m[0].rstrip(".,;*") in known else "", text)


def _tool_log(messages: list[AnyMessage]) -> list[str]:
    """What was called. LangChain tells the model about an error and carries on, so mark it here."""
    failed = {
        m.tool_call_id for m in messages if isinstance(m, ToolMessage) and m.status == "error"
    }
    log = []
    for call in (c for m in messages if isinstance(m, AIMessage) for c in m.tool_calls):
        arguments = ", ".join(f"{name}={value!r}" for name, value in call["args"].items())
        log.append(f"{call['name']}({arguments}){FAILED if call['id'] in failed else ''}")
    return log


def _cost(call: AIMessage) -> float:
    usage = call.usage_metadata
    details = usage.get("input_token_details", {})
    return costs.cost(
        get_settings().chat_model,
        usage["input_tokens"],
        usage["output_tokens"],
        cache_read=details.get("cache_read") or 0,
        cache_write=(details.get("cache_creation") or 0)
        + (details.get("ephemeral_5m_input_tokens") or 0),
    )
