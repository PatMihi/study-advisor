# Evaluation: is it getting better?

*23 December 2026. Phase 3.*

> The numbers and commands here are from phase 3. There are now 74 questions, a new judge replaces
> `--strong-judge`, and a run costs about $0.27. See [The agent](06-agent.md).

Without a fixed test, every change is judged by a few questions and a feeling. Now the same 44
questions are asked every time, and the answers are scored automatically.

## The questions

[questions.toml](../evals/questions.toml) holds Slovak questions with expected answers:

| Group | Tests | Count |
|---|---|---|
| fact | Exact details of one subject | 8 |
| topic | Search by meaning | 11 |
| prog | Programme descriptions and admission | 7 |
| db | Lists, counts, comparisons | 8 |
| informal | Typos, slang, no diacritics | 5 |
| unknown | Not in the data; the right answer is "I don't know" | 5 |

Expected answers come from the data. Where the database can prove one, the SQL query is stored next
to it, and an ordinary test fails if the data ever changes.

## Three measurements

1. **Search**: did the right texts reach the model? Plain arithmetic, no LLM ([search_score.py](../src/study_advisor/evaluation/search_score.py)).
2. **Correctness**: does the answer agree with the expected one? A second model decides, called an *LLM judge* ([judge.py](../src/study_advisor/evaluation/judge.py)).
3. **To check**: claims the judge could not find in the sources.

Measuring search separately shows *where* a bad answer comes from. If the right text was not found,
a better prompt or a stronger model cannot help.

The verdicts are correct, partial, declined and wrong. *Declined* is separate from *wrong* on
purpose: for an applicant, "I don't know" is harmless, but a confident mistake is not.

## Can the judge be trusted?

A judge is also an LLM, so it was tested too:

- **Haiku against Sonnet.** They agreed on 39 of the same 44 answers. Claude read the five differences and sided with Sonnet each time. Haiku is good enough for everyday checks; `--strong-judge` uses Sonnet for decisions.
- **"To check" is not a score.** Most flags are false alarms, such as fair advice. Some are real, so they are worth reading.
- **Chance.** Two identical runs differed in 3 verdicts. A change of one to three answers proves nothing.

The judge has not been compared with a human yet. The best check is yours: open a result file, read
ten answers, and see whether you agree with each `verdict`.

## Baseline

Two runs with the same settings, judged by Sonnet:

| Group | Questions | Correct, run 1 | Correct, run 2 |
|---|---|---|---|
| fact | 8 | 7 | 7 |
| topic | 11 | 10 | 10 |
| prog | 7 | 4 | 3 |
| db | 8 | 1 | 1 |
| informal | 5 | 3 | 3 |
| unknown | 5 | 5 | 5 |
| **All** | **44** | **30** | **29** |

Wrong answers: 3 and 4. The rest were partial or declined. Search found 80% of what was needed.

## What it found

| Problem | Example | Where to fix it |
|---|---|---|
| Graduate profiles push out admission rules | All three failed admission questions got none of the admission text | Phase 4 |
| Short words are misunderstood | "dane" (taxes) found databases and data mining, probably because it resembles "data" | Phase 4, keyword search |
| A missing text becomes a false "no" | "Is AI compulsory in hospodárska informatika?" was answered no, but it is | Phase 4 |
| Lists and comparisons | First-year subjects, longest programme | Phase 5, database tools |

The false "no" is the most serious one, because it sounds certain.

## Use it

```powershell
uv run study-advisor eval --search-only
uv run study-advisor eval --note "what I changed"
uv run study-advisor eval --strong-judge --langsmith --note "what I changed"
```

| Run | Cost |
|---|---|
| `--search-only` | Practically nothing |
| Default | About $0.10 |
| `--strong-judge` | About $0.26 |

Results are saved in `evals/results/`. With `--langsmith`, runs can also be compared side by side in
LangSmith, under Datasets & Experiments.

LangSmith may show a notice about deprecated endpoints. Its own library (0.18.2) still uses an old
address, `/sessions`, when it uploads a run. LangSmith plans to remove that address on 1 July 2027.
The other commands and `--trace` do not use it.
