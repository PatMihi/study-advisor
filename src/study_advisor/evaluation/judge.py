"""Score the answers with an LLM as a judge.

Meaning cannot be compared with `==`, so a second model reads each answer. Two separate questions
are asked, because an answer can fail in two ways:

- correctness: does it agree with the expected answer?
- grounding: does every claim come from the texts that search found, or was it made up?

A judge makes mistakes too. It gives a reason first, so that its verdicts can be checked.
"""

from typing import Literal

from pydantic import BaseModel, Field

from study_advisor import costs
from study_advisor.evaluation.questions import Question
from study_advisor.rag.by_hand import anthropic_client
from study_advisor.rag.prompt import Answer, user_message
from study_advisor.settings import get_settings

MAX_TOKENS = 4000

CORRECTNESS = """\
You grade answers of a Slovak chatbot that advises applicants to a university faculty.
You get the question, the expected answer and the chatbot's answer. The expected answer is true.
Compare the meaning, not the wording. Verdicts:

- correct: says everything the expected answer requires. If the expected answer is that the
  information is missing, saying so is correct.
- partial: says part of what is required, and nothing that contradicts the expected answer.
- declined: honestly says it does not know or cannot see the data, and gives no answer to the
  question, although the expected answer has one.
- wrong: contradicts the expected answer, includes something it rules out, or gives a misleading
  answer to the question.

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


def correctness(question: Question, answer_text: str, model: str) -> tuple[Correctness, float]:
    content = (
        f"<question>{question.question}</question>\n"
        f"<expected>{question.expected}</expected>\n"
        f"<answer>{answer_text}</answer>"
    )
    return _ask(CORRECTNESS, content, Correctness, model)


def grounding(question: Question, answer: Answer) -> tuple[Grounding, float]:
    """Most flags are false alarms, so they say what to read and are not a score."""
    content = f"{user_message(question.question, answer.sources)}\n\n<answer>{answer.text}</answer>"
    return _ask(GROUNDING, content, Grounding, get_settings().judge_model)
