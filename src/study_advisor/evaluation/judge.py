"""Score the answers with an LLM as a judge.

Meaning cannot be compared with `==`, so a second model reads each answer. Two separate questions
are asked, because an answer can fail in two ways:

- correctness: does it agree with the expected answer?
- grounding: does every claim come from the texts that search found, or was it made up?

Correctness has two judges. Jev is almost free and says how sure it is. When it is not sure, Claude
Sonnet decides and writes a reason. On 272 saved answers, Jev was sure in 200 cases and agreed with
Sonnet in all of them; in the other 72 it agreed in 52.
"""

from typing import Literal

from pydantic import BaseModel, Field

from study_advisor import costs
from study_advisor.evaluation import jev
from study_advisor.evaluation.questions import Question
from study_advisor.rag.by_hand import anthropic_client
from study_advisor.rag.prompt import Answer, user_message
from study_advisor.settings import get_settings

MAX_TOKENS = 4000
SURE = 0.9  # below this confidence, Sonnet decides

VERDICTS = {
    "correct": "Says everything the expected answer requires. If the expected answer is that the "
    "information is missing, saying so is correct.",
    "partial": "Says part of what is required, and nothing that contradicts the expected answer.",
    "declined": "Honestly says it does not know or cannot see the data, and gives no answer to the "
    "question, although the expected answer has one.",
    "wrong": "Contradicts the expected answer, includes something it rules out, or gives a "
    "misleading answer to the question.",
}

CORRECTNESS = f"""\
You grade answers of a Slovak chatbot that advises applicants to a university faculty.
You get the question, the expected answer and the chatbot's answer. The expected answer is true.
If there are earlier messages, they show what the question refers to.
Compare the meaning, not the wording. Verdicts:

{"\n".join(f"- {verdict}: {meaning}" for verdict, meaning in VERDICTS.items())}

Extra details that the expected answer does not mention are not a mistake. Grade only against the
expected answer; do not use your own knowledge of the faculty."""

GROUNDING = """\
You check whether a Slovak chatbot made anything up. You get the source texts with a question, and
the chatbot's answer. The chatbot advises applicants to the Faculty of Economic Informatics,
University of Economics in Bratislava, and was told that its data is for 2025/2026.

List each claim about the faculty's subjects, programmes, admission or graduates that the sources
do not support or that they contradict. Quote each one briefly in Slovak.

Never list: where to look or whom to ask, general advice, explanations of common terms, remarks
about what the sources contain or lack, anything from the paragraph above, or fair paraphrases and
summaries. If nothing is left, return an empty list."""


class Correctness(BaseModel):
    reason: str = Field(description="One or two sentences in English")
    verdict: Literal["correct", "partial", "declined", "wrong"]


class Grounding(BaseModel):
    unsupported_claims: list[str]


def _ask(system: str, content: str, schema: type[BaseModel], model: str):
    response = anthropic_client().messages.parse(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": content}],
        output_format=schema,
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"The judge did not finish: {response.stop_reason}")
    usage = response.usage
    return response.parsed_output, costs.cost(model, usage.input_tokens, usage.output_tokens)


def correctness(question: Question, answer_text: str) -> tuple[Correctness, float]:
    parts = {
        "earlier_messages": "\n".join(question.before),
        "question": question.question,
        "expected": question.expected,
        "answer": answer_text,
    }
    parts = {name: text for name, text in parts.items() if text}
    settings, cost = get_settings(), 0.0
    if settings.typesafe_api_key:
        verdict, confidence, cost = jev.choose(parts, CORRECTNESS, VERDICTS)
        if confidence >= SURE:
            return Correctness(reason=f"Jev, {confidence:.0%} sure", verdict=verdict), cost
    content = "\n".join(f"<{name}>{text}</{name}>" for name, text in parts.items())
    result, sonnet_cost = _ask(CORRECTNESS, content, Correctness, settings.strong_judge_model)
    return result, cost + sonnet_cost


def grounding(question: Question, answer: Answer) -> tuple[Grounding, float]:
    """Most flags are false alarms, so they say what to read and are not a score."""
    asked = "\n".join([*question.before, question.question])
    content = f"{user_message(asked, answer.sources)}\n\n<answer>{answer.text}</answer>"
    return _ask(GROUNDING, content, Grounding, get_settings().judge_model)
