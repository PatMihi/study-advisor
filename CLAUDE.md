# Study advisor

Slovak-language assistant that helps applicants choose a programme at FHI EUBA. A learning project
that should also become a good showcase. Current plan: `docs/10-next-steps.md`. How it works:
`docs/09-architecture.md`; keep its diagrams true when the structure changes.

## Working together

- The user reviews and learns; Claude writes the code. Keep pull requests small and explain LLM and
  RAG choices in plain words.
- Propose new tools, skills, MCP servers or paid services first. Add them only after approval.
- One branch and pull request per piece of work. Never push to `main`; the user merges.
- Before any paid batch job, state the expected cost. Never call paid APIs in ordinary tests.

## Commands

- `uv run study-advisor download`: dated copy of the public data (skips existing files)
- `uv run study-advisor build`: rebuild the database and report; exits with 1 if there are problems
- `uv run study-advisor tag`: score topics of new or changed subjects with Jev, then build again
  (paid; all of them cost $0.03); `--check` compares the models with a person's scores
- `docker compose up -d`: start Qdrant, needed by the next six
- `uv run study-advisor index`: embed new or changed documents (paid; all of them cost $0.05)
- `uv run study-advisor search "..."`: what a question finds, without an answer
- `uv run study-advisor ask "..."`: Slovak answer (paid, about $0.0015); `--steps`, `--trace`
- `uv run study-advisor chat`: the same with memory
- `uv run study-advisor web`: the web page at http://localhost:8501 (chat is paid, tables are free)
- `uv run study-advisor publish`: send database and vectors to the private repository
  `study-advisor-data` for the online version (`docs/12-online.md`); only after the user agrees
- `uv run study-advisor eval --note "..."`: score the 105 test questions (paid, $0.33; `--only advice
  chat` for a part; `--search-only` free). See the `run-evals` skill
- `uv run pytest`: all tests; `-m "not data"` skips those needing downloaded data
- GitHub runs Ruff and the tests on every pull request, without data and API keys, so 77 tests are
  skipped there: run all of them here first
- `uv run ruff check .`: lint (a hook also formats files after each edit)

## Rules for the data

- Facts (credits, semesters, teachers) come from SQLite, never from LLM memory.
- The catalogue decides subject facts; the study plan decides structure. Calculate shares such as
  "how much maths" from `plan_slot`: the catalogue lists every alternative, so its credits add up
  to too much.
- No personal data beyond teacher names: no e-mails, staff profiles or named graduates.
- Do not touch `/data/admin/` or login paths on the site, and do not work around blocked pages.
- This repository is public. `data/` and `.env` are never committed, and the data is never attached to
  a release here: it belongs in the private repository `study-advisor-data`.
- Judgement calls about study plans go in `curated/study_plans.toml` with a comment, not in code.
- Admission, dates, dormitories and other faculty facts are in `curated/faculty_info.toml`, written by
  hand from public sources; update them every year (`docs/13-faculty-information.md`).
- Topics of subjects in `curated/subject_topics.json` come from a model: never edit them by hand.
  After changing `enrich/topics.py`, run `tag --check` first.

## Conventions

- Code, comments and docs in English; prompts to users, answers and test questions in Slovak.
- Never tune on the `held-` questions: they show whether a change helps in general.
- The agent in `agent/` is the real advisor. `rag/by_hand.py` and the answer in
  `rag/with_langchain.py` stay only for learning; keep them simple.
- Judge a change to search, prompt or model by an evaluation run, not by a few examples.
- Always pass `encoding="utf-8"`: the Windows default breaks Slovak text.
