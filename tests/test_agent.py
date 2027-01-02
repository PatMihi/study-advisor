"""Tests of the agent with a fake model: no keys, no network, no cost."""

from types import SimpleNamespace

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from study_advisor import config, costs
from study_advisor.agent import advisor, facts, tools
from study_advisor.rag.prompt import FAILED, Source

needs_data = [
    pytest.mark.data,
    pytest.mark.skipif(not config.DB_PATH.exists(), reason="run `study-advisor build` first"),
]


def source(id: str, text: str = "text") -> Source:
    return Source(id=id, title=id, code="X", url="u", text=text, score=1.0)


def test_citations_become_numbers_and_made_up_ones_disappear():
    sources = [source("subject/A1"), source("programme/bHI_22/overview"), source("subject/C3")]
    text, ordered = advisor.number_citations(
        "Áno [bHI_22/overview]. Aj toto [A1, bHI_22/overview]. Toto nie [Z9].", sources
    )
    assert text == "Áno [1]. Aj toto [2][1]. Toto nie ."
    text, _ = advisor.number_citations("Áno [A1 – Etika, bHI_22/A1]. [bežný text]", sources)
    assert text == "Áno [1]. [bežný text]"
    assert [s.id for s in ordered] == ["programme/bHI_22/overview", "subject/A1", "subject/C3"]


class FakeModel(GenericFakeChatModel):
    def bind_tools(self, _tools, **_kwargs):
        return self


def message(text: str = "", calls=()) -> AIMessage:
    return AIMessage(
        text,
        tool_calls=[{"name": n, "args": a, "id": str(i)} for i, (n, a) in enumerate(calls)],
        usage_metadata={"input_tokens": 1000, "output_tokens": 0, "total_tokens": 1000},
        response_metadata={"stop_reason": "tool_use" if calls else "end_turn"},
    )


@pytest.fixture
def scripted(monkeypatch):
    """An agent whose model says what the test tells it to."""

    def use(*messages: AIMessage) -> None:
        model = FakeModel(messages=iter(messages), disable_streaming=True)
        monkeypatch.setattr(advisor.with_langchain, "chat_model", lambda: model)

    settings = SimpleNamespace(chat_model="claude-haiku-5-5")
    monkeypatch.setattr(advisor, "get_settings", lambda: settings)
    monkeypatch.setattr(facts, "programme_list", lambda: source("faculty/programmes"))
    monkeypatch.setattr(facts, "subjects", lambda name, code: [source("subject/A1", name)])
    advisor.agent.cache_clear()
    yield use
    advisor.agent.cache_clear()


@pytest.mark.filterwarnings("ignore:AnthropicPromptCachingMiddleware")
def test_agent_calls_tools_and_remembers_the_conversation(scripted):
    scripted(
        message(calls=[("get_subject", {"name": "Etika"})]),
        message("Áno [A1]."),
        message("Ako som povedal [A1]."),
    )
    thread = advisor.new_thread()
    steps = []
    first = advisor.reply("Je tu etika?", thread, on_step=steps.append)
    second = advisor.reply("Naozaj?", thread)

    assert first.text == "Áno [1]."
    assert first.tools == ["get_subject(name='Etika')"]
    assert set(steps) == {"get_subject"}
    assert first.sources[0].text == "Etika"
    assert second.text == "Ako som povedal [1]."  # the source comes from the earlier message
    assert second.tools == []
    assert (first.input_tokens, second.input_tokens) == (2000, 1000)
    assert first.cost == pytest.approx(2 * second.cost)


@pytest.mark.filterwarnings("ignore:AnthropicPromptCachingMiddleware")
def test_another_agent_continues_the_conversation(scripted):
    scripted(message(calls=[("get_subject", {"name": "Etika"})]), message("Áno."), message("Čo?"))
    thread = advisor.new_thread()
    advisor.reply("Je tu etika?", thread)
    advisor.agent.cache_clear()
    assert "subject/A1" in [s.id for s in advisor.reply("Naozaj?", thread).sources]


def test_subject_from_a_list_is_cited_with_the_list():
    options = Source("programme/iDSE_22/options", "Výber", "iDSE_22", "u", "- Hry (IIB21260, 6)", 1)
    text, _ = advisor.number_citations("Teória hier [IIB21260], iné [IIB99999].", [options])
    assert text == "Teória hier [1], iné ."


def test_programme_that_was_not_looked_up_is_cited_from_the_list():
    listed = Source("faculty/programmes", "Zoznam", "FHI", "u", "text", 1.0)
    text, cited = advisor.number_citations("Má veľa matematiky [iAKT_22/overview].", [listed])
    assert text == "Má veľa matematiky [1]."
    assert cited == [listed]


def test_old_lookups_are_not_sent_again():
    question, later = HumanMessage("Je tu etika?"), HumanMessage("Naozaj?")
    call = message(calls=[("get_subject", {"name": "Etika"})])
    result = ToolMessage("dlhý text", tool_call_id="0")
    answer = AIMessage([{"type": "thinking", "thinking": "hm", "signature": "s"}, "Áno [A1]."])

    sent = advisor.without_old_lookups([question, call, result, answer, later, call, result])
    assert sent[0] == question
    assert sent[1].content == "Áno [A1]."
    assert sent[2:] == [later, call, result]


@pytest.mark.filterwarnings("ignore:AnthropicPromptCachingMiddleware")
def test_conversations_are_separate(scripted):
    scripted(message(calls=[("get_subject", {"name": "Etika"})]), message("Áno."), message("Čo?"))
    advisor.answer("Je tu etika?")
    assert [s.id for s in advisor.answer("Naozaj?").sources] == ["faculty/programmes"]


@pytest.mark.filterwarnings("ignore:AnthropicPromptCachingMiddleware")
def test_failed_tool_call_is_visible(scripted):
    scripted(message(calls=[("search", {"query": "etika", "level": "nonsense"})]), message("Nič."))
    [call] = advisor.answer("Je tu etika?").tools
    assert call.endswith(FAILED)


def test_cached_tokens_are_cheaper():
    full = costs.cost("claude-haiku-5-5", 1_000_000)
    assert costs.cost("claude-haiku-5-5", 1_000_000, cache_read=1_000_000) == full / 10


def test_every_tool_has_a_description_of_every_argument():
    for tool in tools.TOOLS:
        assert all("description" in argument for argument in tool.args.values()), tool.name


class TestFacts:
    """Compared with numbers checked by hand in the real database."""

    pytestmark = needs_data

    @pytest.mark.parametrize("name", ["Matematika II", "matematika 2", "Matematyka II"])
    def test_all_versions_of_a_subject(self, name):
        assert [s.code for s in facts.subjects(name)] == ["IIC21020", "IIC21021", "IIC21022"]

    def test_one_version_of_a_subject(self):
        [found] = facts.subjects("matematika i", "bHI_22")
        assert found.code == "IIC21011"
        assert "A 6 %, B 9 %, C 13 %, D 21 %, E 37 %, FX 14 %" in found.text
        assert "1. ročník, 1. semester štúdia (zimný semester)" in found.text

    def test_content_of_many_versions_is_given_once(self):
        texts = [s.text for s in facts.subjects("Matematika I")]
        assert len(texts) == 4
        assert sum("Osnova: Funkcie jednej" in text for text in texts) == 1
        assert sum("Obsah je rovnaký" in text for text in texts) == 3

    def test_name_with_a_mistake_and_no_number_means_all_parts(self):
        names = {s.title for s in facts.subjects("teoria pravdepnosti")}
        assert names == {"Teória pravdepodobnosti I", "Teória pravdepodobnosti II"}

    def test_specialisations_are_named(self):
        text = facts.programme("iDSE_22", "overview").text
        assert "jedno z 3 zameraní" in text
        assert "skupina Operačný výskum: " in text
        assert "Zamerania" not in facts.programme("bHI_22", "overview").text

    def test_unknown_subject(self):
        assert facts.subjects("Kvantové počítače III") == []
        assert facts.subjects("  ") == []

    def test_compare_counts_only_compulsory_subjects(self):
        found = facts.compare(["matemat"], "bakalársky")
        assert [s.code for s in found] == ["bDSE_22", "bDAK_25", "bHI_22", "bUC_22"]
        assert "spolu 21 z 180 kreditov" in found[0].text

    def test_optional_subjects_are_described_by_group(self):
        text = facts.programme("iDSE_22", "options").text
        assert text.index("skupina Ekonometria:") < text.index("skupina Operačný výskum:")
        assert "Výberové predmety, ktoré si študent má vybrať: 2, 4. semester (4 kr.)" in text
        assert "Teória hier (IIB21260" in text
        assert "rovnaký obsah ako Simulačné modely" in text
        assert len(text) < 20_000

    def test_compare_by_topic(self):
        found = facts.compare_topics(["programovanie a IT"], "bakalársky")
        assert [s.code for s in found] == ["bHI_22", "bDAK_25", "bDSE_22", "bUC_22"]
        assert "Softvérové nástroje analýzy dát" in found[1].text  # the name does not say coding
        mathematics = facts.compare_topics(["matematika"], "inžiniersky")
        assert mathematics[0].code == "iAKT_22"
        assert "Optimálne programovanie I" in " ".join(s.text for s in mathematics)

    def test_languages_come_from_the_study_plan(self):
        found = {s.code: s.text for s in facts.compare_topics(["cudzie jazyky"], "bakalársky")}
        assert "spolu 12 z 180 kreditov" in found["bUC_22"]
        assert "spolu 6 z 180 kreditov" in found["bHI_22"]

    def test_subjects_in_english_are_not_language_lessons(self):
        names = [s.title for s in facts.subjects_in_english()]
        assert "Artificial Intelligence for Economists" in names
        assert not any("Odborný" in name or "konverzácia" in name for name in names)

    @pytest.mark.parametrize(
        ("name", "exact"),
        [
            ("silvia komara", True),
            ("Komara Silvia", True),
            ("Ing. Silvia Komara, PhD.", True),
            ("komary", False),  # "u Komary"
            ("Mária Komara", False),  # only the surname is right, which the model has to know
        ],
    )
    def test_teacher_is_found_by_any_form_of_the_name(self, name, exact):
        assert facts.find_teachers(name) == (["Ing. Silvia Komara, PhD."], exact)

    def test_list_of_a_teacher_is_complete(self):
        *subjects, seminars = facts.taught_by("Ing. Silvia Komara, PhD.")
        names = {s.title for s in subjects}
        assert (len(subjects), len(names)) == (8, 6)
        assert {"Machine learning", "Analýza časových radov"} <= names
        assert "Seminár k bakalárskej práci I, Seminár k bakalárskej práci II, " in seminars.text

    def test_teachers_with_the_same_surname_stay_apart(self):
        text, sources = tools.get_subjects_by_teacher.func("novák")
        assert "Ing. Marcel Novák, PhD., počet predmetov 1: Základy ekonómie" in text
        assert "Mgr. Dajana Novák, počet predmetov 3: " in text
        assert len(sources) == 5

    def test_thesis_seminars_do_not_count_as_subjects(self):
        text, _ = tools.get_subjects_by_teacher.func("Komara")
        assert "počet predmetov 6: Analýza časových radov, Machine learning, " in text
        assert '<podklad oznacenie="silvia_komara">' in text
        text, [source] = tools.get_subjects_by_teacher.func("Surovičová")
        assert "počet predmetov 0: žiadne" in text
        assert "vedie aj semináre" in source["text"]

    @pytest.mark.parametrize("name", ["Ján Hraško", "PhD.", " "])
    def test_unknown_teacher(self, name):
        text, sources = tools.get_subjects_by_teacher.func(name)
        assert "Nikto s takým menom" in text
        assert sources == []

    def test_first_name_alone_gives_only_names(self):
        text, sources = tools.get_subjects_by_teacher.func("Peter")
        assert "treba celé meno" in text
        assert sources == []

    def test_topics_and_placement_are_in_the_list_of_programmes(self):
        text = facts.programme_list().text
        assert "programovanie a IT 37%" in text
        assert "Odborná prax vo firme: 70 kreditov" in text

    def test_hardest_subjects_ignore_tiny_groups(self):
        [found] = facts.failure_rates("bDAK_25")
        assert "Základy ekonómie 16 %, Matematika II 13 %" in found.text  # 12 took Matematika I

    def test_programme_texts(self):
        assert "Prehľad" in facts.programme("bHI_22", "overview").text
        assert "R a Python" in facts.programme("bDSE_22", "graduate").text
        assert "Skúška sú dva písomné testy" in facts.programme("bDAK_25", "admission").text
        assert "motivačného listu" not in facts.programme("iDSE_22", "admission").text
        assert "stáž" in facts.programme("bDAK_25", "graduate").text
        assert facts.programme("nothing", "overview") is None
