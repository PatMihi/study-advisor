# Study advisor

A learning project: a chat assistant that helps applicants choose a study programme at the
Faculty of Economic Informatics, University of Economics in Bratislava. It answers in Slovak and
combines a database of facts with semantic search and an LLM agent.

**Status:** phase 1 of 7, the data pipeline. There is no chat yet.

Not affiliated with the university. The data comes from its public catalogue at
[programy.euba.sk](https://programy.euba.sk) and is not included in this repository.

## Run it

You need [uv](https://docs.astral.sh/uv/). No API keys are needed yet.

```powershell
uv sync
uv run study-advisor download
uv run study-advisor build
uv run pytest
```

`download` fetches about 30 files slowly, on purpose. `build` creates `data/advisor.sqlite` and
`data/data-report.md`.

## Where things are

| Path | Contents |
|---|---|
| `src/study_advisor/ingest/` | Download, cleaning, PDF reading, database |
| `src/study_advisor/models.py` | The clean data types; start reading here |
| `curated/study_plans.toml` | Hand-made decisions linking study plans to subjects |
| `docs/` | Assessment and technical plan |
