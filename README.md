# Study advisor

A learning project: a chat assistant that helps applicants choose a study programme at the
Faculty of Economic Informatics, University of Economics in Bratislava. It answers in Slovak and
combines a database of facts with semantic search and an LLM agent.

**Status:** ten phases are done, [the next ones are planned](docs/10-next-steps.md). It holds a conversation on a web page or on the command line,
looks facts up in a database and is measured on 102 test questions. The page runs on your own
computer or [online](docs/12-online.md).

```mermaid
flowchart LR
    visitor(["Applicant"]) --> web["Streamlit page"]
    web --> agent["LangChain agent"]
    agent <--> claude{{"Claude Haiku 5.5"}}
    agent <--> tools["8 tools"]
    tools --> sqlite[("SQLite<br/>exact facts")]
    tools --> qdrant[("Qdrant<br/>search by meaning")]
```

The whole picture with more diagrams: [How the app works](docs/09-architecture.md).

Not affiliated with the university. The data comes from its public catalogue at
[programy.euba.sk](https://programy.euba.sk) and is not included in this repository; `download` gets
it from there.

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
| `docs/` | Assessment, technical plan and guides to each phase; start with [how the app works](docs/09-architecture.md) |

## Licence

The code is under the [MIT licence](LICENSE): use it as you like. The licence does not cover texts of
the university, which appear in `curated/faculty_info.toml` and in the saved answers in
`evals/results/`.
