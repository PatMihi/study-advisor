"""The web page, run without a browser and without calling any model."""

import pytest
from streamlit.testing.v1 import AppTest

from study_advisor import config
from study_advisor.agent import advisor
from study_advisor.agent.tools import TOOLS
from study_advisor.app import budget, chat
from study_advisor.rag.prompt import Answer, Source


def needs_data(test):
    """The chat pages work with a made-up advisor alone; the pages with tables need the database."""
    missing = pytest.mark.skipif(
        not config.DB_PATH.exists(), reason="run `study-advisor build` first"
    )
    return pytest.mark.data(missing(test))


def page(name: str) -> AppTest:
    """One page on its own: AppTest cannot open pages of `st.navigation` that are functions."""
    script = f"from study_advisor.app import {name}\n{name}.show()"
    return AppTest.from_string(script, default_timeout=30).run()


@pytest.fixture(autouse=True)
def nothing_spent(monkeypatch):
    monkeypatch.setattr(budget, "_spent", 0.0)


@pytest.fixture
def answers(monkeypatch):
    def reply(question, thread, on_step, on_text):
        on_step("search")
        on_text("Áno")
        used = Source("subject/A1", "Etika", "A1", "https://example.org/a1", "text", 1.0)
        unused = Source("subject/A2", "Iné", "A2", "https://example.org/a2", "text", 1.0)
        return Answer(f"Odpoveď na: {question} [1]", [used, unused], 1, 1, 0.0)

    monkeypatch.setattr(advisor, "reply", reply)


def test_whole_app_starts():
    app = AppTest.from_file(str(config.ROOT / "streamlit_app.py"), default_timeout=30)
    app.run()
    assert not app.exception
    assert "neoficiálny" in app.sidebar.caption[0].value


def test_conversation_and_new_start(answers):
    app = page("chat")
    app.chat_input[0].set_value("Je tu etika?").run()
    assert not app.exception
    shown = [m.markdown[0].value for m in app.chat_message]
    assert shown == [chat.GREETING, "Je tu etika?", "Odpoveď na: Je tu etika? [1]"]
    assert chat.NOTICE in [caption.value for caption in app.caption]
    assert app.expander[0].label == "Zdroje (1)"  # only the source that the answer cites

    first_thread = app.session_state.thread
    next(b for b in app.button if b.label == "Nový rozhovor").click().run()
    assert len(app.chat_message) == 1  # only the greeting
    assert app.session_state.thread != first_thread


def test_daily_limit_closes_the_chat(answers):
    budget.add(100)
    app = page("chat")
    assert app.chat_input[0].disabled
    app.button[0].click().run()  # an example question must not get around the limit
    assert len(app.chat_message) == 1  # only the greeting


def test_example_question_is_asked(answers):
    app = page("chat")
    app.button[0].click().run()
    assert app.chat_message[1].markdown[0].value == chat.EXAMPLES[0]


def test_failure_is_explained_and_the_page_stays_usable(monkeypatch):
    def fail(*_, **__):
        raise RuntimeError("no connection")

    monkeypatch.setattr(advisor, "reply", fail)
    app = page("chat")
    app.chat_input[0].set_value("Je tu etika?").run()
    assert not app.exception
    assert "Skús to o chvíľu znova" in app.error[0].value
    assert not app.chat_input[0].disabled


def test_every_tool_has_a_description_for_the_visitor():
    assert set(chat.STEPS) == {tool.name for tool in TOOLS}


@needs_data
def test_programme_page_shows_the_whole_plan():
    app = page("programmes")
    app.selectbox[0].set_value("iDSE_22").run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["2", "120", "2."]
    headings = [s.value for s in app.subheader]
    assert "2. ročník, 4. semester" in headings
    assert "Operačný výskum" in headings


@needs_data
def test_address_opens_the_programme():
    app = AppTest.from_string("from study_advisor.app import programmes\nprogrammes.show()")
    app.query_params["program"] = "iAKT_22"
    app.run(timeout=30)
    assert app.selectbox[0].value == "iAKT_22"


@needs_data
def test_comparison_puts_the_most_first():
    app = page("comparison")
    assert not app.exception
    assert app.dataframe[0].value["Program"].iloc[0] == "data science v ekonómii"
    app.pills[0].set_value("programovanie a IT").run()
    assert app.dataframe[0].value["Program"].iloc[0] == "hospodárska informatika"
