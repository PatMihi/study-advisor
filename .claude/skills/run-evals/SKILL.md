---
name: run-evals
description: Run the study advisor's test questions and compare with the last run. Use after changing search, documents, the prompt or a model, or when asked whether a change helped.
---

# Run the evaluation

1. Check that Qdrant runs (`docker compose ps`) and that the index is current
   (`uv run study-advisor index`).
2. If only search or documents changed, start with `uv run study-advisor eval --search-only`.
   It costs almost nothing and takes about 25 seconds.
3. State the cost, then run `uv run study-advisor eval --note "<what changed>"`. It takes a bit
   over a minute.
   - About $0.25 with the default judge, for everyday checks.
   - About $0.50 with `--strong-judge`, before a decision or a pull request. The saved baselines
     use it. Compare only runs with the same judge (`judge_model` in the result file).
   - `--langsmith` also shows the run in LangSmith.
4. Compare the `held` group separately. It was never used for tuning, so if only the other groups
   improve, the change fits the test and not real questions.
5. Read every answer whose verdict changed, in the newest file in `evals/results/`. Say whether
   you agree with the judge.
6. Report in plain words: what got better, what got worse, and whether it is more than chance.
   Identical runs differ in about 3 to 6 verdicts, so repeat the run when the difference is small.

Never change a question or its expected answer just to make a run look better. Fix one only when it
is wrong, say so, and run the baseline again. Commit results only for runs that support a decision.
