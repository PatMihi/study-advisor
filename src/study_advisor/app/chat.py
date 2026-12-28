"""The conversation. The advisor itself is in agent/; this only shows it.

Streamlit runs this file again from the top after every click, so everything that should last is
kept in `st.session_state`, separately for each visitor.
"""

import logging

import streamlit as st

from study_advisor import online
from study_advisor.agent import advisor
from study_advisor.app import budget
from study_advisor.rag.prompt import Answer

MAX_QUESTIONS = 30  # in one conversation; a limit on what one visitor can cost
MAX_CHARACTERS = 500

EXAMPLES = [
    "Bavia ma čísla a dáta. Aké smery sa tu dajú študovať?",
    "Na ktorom bakalárskom programe je najmenej matematiky?",
    "Budem sa tu učiť o umelej inteligencii?",
    "Dokedy si mám podať prihlášku a ako vyzerajú prijímačky?",
    "Aký je rozdiel medzi zameraniami data science na inžinierskom stupni?",
]
STEPS = {  # what the visitor sees while the agent works
    "search": "Hľadám v opisoch predmetov a programov",
    "get_subject": "Čítam o predmete",
    "get_programme": "Čítam o študijnom programe",
    "compare_programmes": "Porovnávam programy podľa tém",
    "compare_by_name": "Porovnávam programy podľa predmetov",
    "get_subjects_in_english": "Hľadám predmety v angličtine",
    "get_failure_rates": "Pozerám výsledky študentov",
    "get_faculty_info": "Čítam informácie fakulty",
}


def readable(text: str) -> str:
    """Streamlit would show the text between two dollar signs as a formula."""
    return text.replace("$", "\\$")


def cited(answer: Answer) -> list[str]:
    return [
        f"{number}. [{source.title}]({source.url})"
        for number, source in enumerate(answer.sources, start=1)
        if f"[{number}]" in answer.text
    ]


def _start() -> None:
    st.session_state.thread = advisor.new_thread()
    st.session_state.messages = []  # (role, text, links to sources)


def _show(role: str, text: str, sources: list[str]) -> None:
    with st.chat_message(role):
        st.markdown(readable(text))
        if sources:
            with st.expander(f"Zdroje ({len(sources)})"):
                st.markdown("\n".join(sources))


def _reply(question: str) -> None:
    with st.chat_message("assistant"):
        status, text = st.status("Premýšľam…"), st.empty()
        try:
            answer = advisor.reply(
                question,
                st.session_state.thread,
                on_step=lambda tool: status.update(label=f"{STEPS.get(tool, 'Hľadám')}…"),
                on_text=lambda partial: text.markdown(readable(partial)),
            )
        except Exception:  # the visitor gets a clear message, the reason goes to the log
            budget.add(budget.UNKNOWN)
            logging.getLogger(__name__).exception("The advisor failed")
            status.update(label="Nepodarilo sa odpovedať", state="error")
            text.error("Niečo sa pokazilo. Skús to o chvíľu znova.")
            return
    budget.add(answer.cost)
    st.session_state.messages.append(("assistant", answer.text, cited(answer)))
    st.rerun()  # shows the final text with numbered sources instead of the partial one


def show() -> None:
    if "thread" not in st.session_state:
        _start()
    messages = st.session_state.messages
    st.title("Študijný poradca FHI")
    st.write("Pýtaj sa na štúdium na Fakulte hospodárskej informatiky EUBA.")
    st.caption(
        "Odpovedá umelá inteligencia a môže sa mýliť. Otázky sa posielajú službám Anthropic "
        "a OpenAI, preto nepíš osobné údaje."
    )

    question = None
    examples = st.empty()  # a place that can be cleared once a question is asked
    if not messages:
        with examples.container():
            for example in EXAMPLES:
                if st.button(example, icon=":material/arrow_forward:"):
                    question = example
    for message in messages:
        _show(*message)
    if messages:
        st.button("Nový rozhovor", icon=":material/refresh:", on_click=_start)

    asked = sum(role == "user" for role, _, _ in messages)
    if asked >= MAX_QUESTIONS:
        st.info("Tento rozhovor je už dlhý. Začni nový.")
    closed = budget.spent() >= online.settings().daily_limit
    if closed:
        st.info("Poradca dnes odpovedal na veľa otázok a oddychuje. Vráť sa zajtra.")
    question = question or st.chat_input(
        "Napíš otázku", max_chars=MAX_CHARACTERS, disabled=closed or asked >= MAX_QUESTIONS
    )
    if question and not closed:
        examples.empty()
        messages.append(("user", question, []))
        _show("user", question, [])
        _reply(question)
