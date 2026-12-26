---
name: run-evals
description: Run the study advisor's test questions and compare with the last run. Use after changing search, documents, the prompt or a model, or when asked whether a change helped.
---

# Run the evaluation

1. Check that Qdrant runs (`docker compose ps`) and that the index is current
   (`uv run study-advisor index`).
2. If only search or documents changed, start with `uv run study-advisor eval --search-only`.
   It costs almost nothing and takes about 25 seconds.
3. While developing, run only a part: `uv run study-advisor eval --only advice db chat` (about
   $0.04, not saved). Never develop on `held`.
4. State the cost (about $0.27), then run `uv run study-advisor eval --note "<what changed>"`. It
   takes about a minute. Do this once or twice per piece of work, to save the user's credit.
   - Jev judges, and Sonnet decides when Jev is not sure. Verdicts agree with the older runs that
     Sonnet judged alone.
   - A warning about failed tool calls makes the run invalid: fix the tool first.
   - `--engine hand` tests basic RAG, `--langsmith` also shows the run in LangSmith.
5. Compare the `held` group separately. It was never used for tuning, so if only the other groups
   improve, the change fits the test and not real questions.
6. Read every answer whose verdict changed, in the newest file in `evals/results/`. Say whether
   you agree with the judge.
7. Report in plain words: what got better, what got worse, and whether it is more than chance.
   Identical runs differ in about 3 to 6 verdicts, so repeat the run when the difference is small.

Never change a question or its expected answer just to make a run look better. Fix one only when it
is wrong, say so, and run the baseline again. Commit results only for runs that support a decision.
