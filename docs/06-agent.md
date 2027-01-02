# The agent

*23 December 2026. Phase 5.*

Basic RAG always does the same thing: search once, then answer. An **agent** decides for itself what
to look up, can do it several times, and remembers the conversation.

| | Phase 4 | Phase 5 |
|---|---|---|
| Correct, same 62 questions | 53 | 60 and 62 (two runs) |
| Correct, all 68 questions | – | 66 and 68 |
| Control group correct | 12 of 12 | 12 of 12 |
| Cost of one answer | about $0.002 | about $0.0015 |

The second run came after two small changes: how old lookups are forgotten (below) and a firmer rule
to say "ty". Two more correct answers are within chance, so read it as "about 66 of 68".

## How it works

1. The model reads the conversation and either asks for a tool or answers.
2. LangChain runs the tool and adds the result to the conversation. Back to step 1.

`create_agent` in [advisor.py](../src/study_advisor/agent/advisor.py) builds this loop on LangGraph.
One question may use at most eight model calls, so an agent going in circles is stopped.

## The tools

| Tool | For | Source |
|---|---|---|
| `search` | Topics and interests | Qdrant, by meaning |
| `get_subject` | One subject, with every version of it | SQLite |
| `get_programme` | Study plan, graduates, admission | SQLite |
| `compare_programmes` | Most, least, how much | SQLite |
| `get_failure_rates` | Subjects that students fail most | SQLite |

The model reads the descriptions in [tools.py](../src/study_advisor/agent/tools.py) to choose, so they
are part of the prompt. The queries in [facts.py](../src/study_advisor/agent/facts.py) are fixed: the
model chooses the inputs but never writes SQL.

**Why teachers have their own tool.** "Who teaches Machine learning?" worked, "What does Silvia Komara
teach?" did not. Search by meaning is good for topics, but a surname has no meaning to compare, and it
returns only the six most similar texts. A complete list for an exact name is a job for the database.

The list of all programmes is short, so it is always in the instructions and needs no tool.

## Memory

LangGraph stores each conversation under an id, in memory only: closing the chat forgets it.

For earlier questions the model sees **what was said, but not the texts that were looked up**. They
would crowd out the new question and cost money each time. In a test, the third question of a chat
sent 57,000 tokens before this change and 11,000 after. If a detail is needed again, the agent looks
it up again.

LangChain's ready-made part for this did not work. Claude signs its hidden reasoning and rejects a
conversation in which anything before it has changed. Removing the reasoning together with the old
texts solves it.

## Sources

The model cites a label such as `[IIA21130]`, and our code turns it into `[1]`. A label that no tool
returned is removed. That stops invented references, but not wrong claims with a real reference.

## Why it became cheaper

The agent makes more calls than basic RAG, but each reads less, because it fetches what it needs
instead of ten texts every time. The instructions are also **cached**: Anthropic remembers them for
five minutes and charges a tenth of the price for reading them again.

## A new judge

Jev, a small model that only chooses between options, judged 272 saved answers that already had a
verdict from Sonnet. It cost $0.006.

| Jev's confidence | Answers | Same verdict as Sonnet |
|---|---|---|
| 90% or more | 200 | 200 |
| Less than 90% | 72 | 52 |

So Jev judges everything, and Sonnet only the cases where Jev is not sure: 6 to 10 of 68. On the
final run, Sonnet checked 20 random verdicts given by Jev alone and agreed with all of them. A full
run now costs about $0.25 instead of $0.47. `--strong-judge` is gone, because it is no longer needed.

The 272 answers are repeated runs of the same questions, so they say less than 272 different ones.

## A mistake worth remembering

The first full run scored 62 of 68 and looked fine, but `search` was broken: it failed whenever no
level of study was given. LangChain passes such errors to the model, which apologised and improvised.
Failed tool calls are now marked, and the evaluation prints a warning.

## After the first real conversations

*26 December 2026.* The user talked to the advisor and wrote down what was odd. Six questions from
those notes are now in the test, as the group `user-`. The score is 73 of 74, and the control group
stays at 12 of 12.

| Note | Cause | Fix |
|---|---|---|
| "I have no content for Matematika I" | Our bug: the tool hid the content when a subject has more than two versions | The content is given once, for all versions that share it |
| Year is missing | Known in the study plan, but never passed on | Year and semester are in the text of each subject |
| Only grades A and FX | The others were never passed on | The whole distribution is given |
| Data science branches are not explained | All three were mixed in one list | The overview names the three specialisations |
| Apologises for earlier answers | It sees its old answers without their sources and starts to doubt them | It is told that they were checked, and to correct them only when a new result disagrees |
| "Budem tu robiť s AI?" was taken as a question about the chatbot | Unclear instructions | One sentence in the instructions |
| Links end with "Bad gateway" | The university's website was down, including its home page | Nothing to fix here |
| Data science and actuarial science are rarely suggested | Search finds single subjects, not directions | Partly by the instructions, properly by the tags in phase 6 |
| Study plan as a table | A command line shows tables poorly | With the web page |

The evaluation also found a bug that a single user would never see. Questions asked at the same
moment could each build their own agent with its own empty memory. All agents now share one.

### "I only know the names"

A second conversation showed the advisor saying it had no details about subjects that it describes
well when asked directly. It had looked up the study plan, which has only names, and took that for
everything there is. A model sees only what its tools returned, so it cannot tell "does not exist"
from "I did not look".

- `get_programme` can now return all optional subjects with a short description. Before, comparing
  the three specialisations would have needed about twenty separate lookups.
- The instructions say what else can be looked up, and forbid claiming that something is missing
  without having looked for it.

## What is still weak

| Problem | Example | Plan |
|---|---|---|
| Comparison reads only names of subjects | "Najmenej programovania" sometimes gives a tie with dátová analytika a kontroling, whose programming is hidden in "Softvérové nástroje analýzy dát" | Solved in [phase 6](07-topics.md) |
| Subjects taught in English | "Odborné predmety po anglicky" is answered differently in each run | Solved in [phase 6](07-topics.md) |
| Descriptions guessed from a name | Lists of subjects get a short explanation that is plausible but not from the data; most of the "to check" flags are this | Open |
| Questions no tool covers | "Kto učí najviac predmetov?" It says so honestly, but mentioned a tool by name | When needed |
| The test is now too easy | With nearly everything correct, it can no longer show an improvement | Questions from real conversations, as above |

## Use it

```powershell
uv run study-advisor chat
uv run study-advisor ask --steps "Kde budem mať najmenej programovania?"
uv run study-advisor eval --only advice chat
uv run study-advisor eval --note "what I changed"
```

`--steps` shows which tools were called, and `--trace` records every step in LangSmith. The older
versions stay for learning: `--engine langchain` and `--engine hand`.
