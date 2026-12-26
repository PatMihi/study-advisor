# Study advisor

A learning project: a chat assistant that helps applicants choose a study programme at the
Faculty of Economic Informatics, University of Economics in Bratislava. It answers in Slovak and
combines a database of facts with semantic search and an LLM agent.

**Status:** phase 7 of 7. It holds a conversation on a web page or on the command line,
looks facts up in a database and is measured on 85 test questions. The page runs only on your own computer.

Not affiliated with the university. The data comes from its public catalogue at
[programy.euba.sk](https://programy.euba.sk) and is not included in this repository.

## Run it

You need [uv](https://docs.astral.sh/uv/), Docker, and API keys for OpenAI and Anthropic. Copy
`.env.example` to `.env` and fill in the keys.

```powershell
uv sync
uv run study-advisor download
uv run study-advisor build
docker compose up -d
uv run study-advisor index
uv run study-advisor ask "Kde sa naučím programovať v Pythone?"
uv run study-advisor chat
uv run study-advisor web
```

`download` fetches about 30 files slowly, on purpose. `build` creates `data/advisor.sqlite` and
`data/data-report.md`. `index` costs about $0.05 the first time and one answer about $0.0015.
Run the tests with `uv run pytest`; they call no paid services.

## Where things are

| Path | Contents |
|---|---|
| `src/study_advisor/ingest/` | Download, cleaning, PDF reading, database |
| `src/study_advisor/rag/` | Embeddings, search and answers, by hand and with LangChain |
| `src/study_advisor/agent/` | The advisor: tools, instructions and memory |
| `src/study_advisor/evaluation/` | Scoring of search and answers |
| `evals/` | Test questions and saved results |
| `src/study_advisor/models.py` | The clean data types; start reading here |
| `curated/study_plans.toml` | Hand-made decisions linking study plans to subjects |
| `curated/subject_topics.json` | How much each subject is about maths, IT and other topics, scored by a model |
| `docs/` | Assessment, technical plan and guides to each phase; the newest is [the web page](docs/08-web-page.md) |
