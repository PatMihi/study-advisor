# Technical plan

*22 December 2026. Builds on the [assessment](01-assessment.md). Phases 1 to 7 are built; other faculties were left out on purpose. Explained in [Basic RAG](03-basic-rag.md), [Evaluation](04-evaluation.md), [Better search](05-better-search.md), [The agent](06-agent.md), [Topics](07-topics.md) and [The web page](08-web-page.md). The plan continues in [Next steps](10-next-steps.md).*

## 1. Data sources

| Source | Gives us | Notes |
|---|---|---|
| `programmes.json`, `subjects.json` | Subjects, credits, semesters, study plans, subject texts | Main source |
| "Opis programu" PDF, one per programme | Graduate profile, admission | The careers section is left out because it names individual graduates. Missing for bDAK_25; some profiles describe the programme's old name |
| Information sheet PDF, one per programme | **Grade distribution per subject**, prerequisites | Read for all 11 programmes; 286 of 311 subjects have results |
| Study plan PDF, one per programme, from [fhi.euba.sk](https://fhi.euba.sk/uchadzaci-o-studium/bakalarske-studium) | **Real structure of the programme**: order, choices, total credits | All 4 bachelor and 4 master programmes; none found for doctoral ones |

Grade distributions are a valuable find for applicants. For *Algorithms and Programming I*, 1,357 students were graded and 7.89% got FX. That lets the assistant answer "how hard is it?" with real numbers. They show results, not difficulty itself, and the assistant should say so.

`teachers.json` is not used. Teacher names come from `subjects.json`, without e-mails.

### How study plans and the catalogue work together

The catalogue lists everything on offer; the study plan says what a student actually takes. Checked by hand for bachelor Data Science:

| Part | Credits |
|---|---|
| Compulsory subjects | 126 |
| Foreign languages, 4 of 18 | 12 |
| Compulsory electives, 1 of 3 and 1 of 4 | 11 |
| Free electives, 3 | 11 |
| Final thesis and state exam | 20 |
| **Total** | **180** |

The total matches the plan exactly. This makes shares such as "how much maths" correct instead of approximate.

- **Linking:** plans have names but no subject codes. Most names match exactly; the rest are placeholders ("Výberový predmet I"), lines broken across rows, or renamed subjects. Matches are proposed automatically, then checked by hand and saved in a small file in the repository.
- **Age:** most plans are from January–February 2023, bDAK_25 is from January 2025 and bHI_22 from October 2026. The Data Science plan still has "Informatika II", where the catalogue has "Úvod do data science v jazyku R a Python".
- **Rule:** the catalogue decides subject facts, the plan decides structure, and differences are reported rather than hidden.
- **Access:** the PDFs download normally, but `fhi.euba.sk` pages refuse scripts. We will not work around that: the few PDF links are listed by hand.

## 2. Database (SQLite)

| Table | One row per | Main columns |
|---|---|---|
| `programme` | programme | code, name, level, form, academic year, profile text, profile_outdated flag |
| `subject` | unique subject | code, name, texts, completion type, language |
| `programme_subject` | subject in a programme | credits, year, semester, compulsory or elective, profile subject |
| `plan_slot` | place in a study plan | semester, credits, either a fixed subject or a choice group |
| `choice_group` | group of alternatives | name, member subjects |
| `subject_teacher` | subject and teacher | name only |
| `grade_stats` | subject | number graded, % A to FX |
| `subject_topic` | subject and topic | score 0 to 3, estimated by a model |

Shares such as "how much maths" are calculated from `plan_slot`, so alternatives are never counted twice.

### Tagging: Jev compared with an LLM

*Done in phase 6: Jev was closer. Results in [Topics](07-topics.md).*

[Jev](https://docs.typesafe.ai/models) by TypeSafe is a model that only makes decisions: it scores text against levels you define and returns probabilities. That is exactly our tagging task, and it has a [LangChain package](https://docs.langchain.com/oss/python/integrations/providers/typesafe).

| | Jev | Claude Haiku 5.5 |
|---|---|---|
| Tagging all FHI subjects | ~$0.02–0.03 | ~$0.10 |
| Output | Score, probabilities, confidence | Score and a written reason |
| Slovak | **Not stated in its documentation** | To be measured too |

Both cost cents, so quality decides, not price. The experiment:

1. You score 30 subjects by hand, without seeing any model's answer.
2. Both models score the same 30.
3. The one closer to you tags the rest. Low-confidence cases get a manual check.

Jev is young (launched September 2026), so tagging sits behind one small interface and can be swapped.

## 3. Search

- **One document per subject** to start: name, goal, outcomes, outline. The median is about 1,000 tokens, so most need no splitting.
- **Programme profiles** are split by section and stored as a separate document type.
- **Metadata** on each document (programme, level, compulsory or not) allows filtered search.
- **Dense search only.** Hybrid search was compared in phase 4 and brought too little for its extra code.

## 4. Agent tools

| Tool | Purpose |
|---|---|
| `search` | Search by meaning |
| `get_subject` | Details of every version, including grade statistics |
| `get_programme` | Study plan by semester, graduates or admission |
| `compare_programmes` | Credits for maths, coding and other topics |
| `compare_by_name` | Credits of subjects with some words in their name |
| `get_subjects_in_english` | Subjects taught in English |
| `get_failure_rates` | Subjects that students fail most often |
| `get_subjects_by_teacher` | All subjects of one teacher |

The list of programmes is always in the instructions, so it needs no tool.

These are fixed, tested functions, not SQL written by the model. That is safer and easier to test. Letting the model write SQL can be a later experiment.

## 5. Project layout

```
school_subjects/
├── CLAUDE.md             instructions for Claude
├── pyproject.toml        dependencies (uv)
├── .env                  API keys, never committed
├── .env.example          key names only
├── docker-compose.yml    Qdrant
├── data/                 downloads and database, never committed
├── docs/
├── src/study_advisor/
│   ├── ingest/           download, clean, load
│   ├── enrich/           topics of subjects, scored by a model
│   ├── rag/              documents, embeddings, search, answers
│   ├── evaluation/       scoring of search and answers
│   ├── agent/            tools, prompts, graph
│   └── app/              Streamlit
├── evals/                test questions and saved results
└── tests/
```

Code, comments and docs are in English. Prompts to users, answers and test questions are in Slovak.

## 6. Good practices from day one

- **Small commits**, one topic each, so they are easy to review.
- **Tests without API calls** for ordinary code; paid tests run only on request.
- **Settings in one place**, including model names, so that swapping a model is one line.
- **Cached LLM and embedding results**, so nothing is paid for twice.
- **Cost shown** for every batch job before it runs.

## 7. Claude setup: proposals for your approval

| # | Proposal | Benefit | Advice |
|---|---|---|---|
| A | `CLAUDE.md` with project rules, commands and decisions | Claude starts every session knowing the project | **Yes, now** |
| B | Block Claude from reading `.env` | Keeps API keys out of conversations | **Yes, now** |
| C | Hook that runs the Ruff formatter and linter after edits | Consistent code without asking | **Yes, now** |
| D | LangChain documentation MCP server | LangChain changes often; avoids outdated code | **Yes, before phase 2** |
| E | Project skill `/run-evals` that runs tests and compares with the last result | Same procedure every time | Phase 3 |
| F | Project skill `/explain` that writes a short learning note after each phase | Supports your main goal, learning | Optional |
| G | Qdrant or SQLite MCP servers | Direct data access for Claude | No, scripts are enough |

Fewer is better: each extra tool uses up context and can distract the model. For D, I would confirm the official server address before adding it.

## 8. Phase 1: what will be delivered

1. Project skeleton with git, `uv`, and approved items from section 7
2. Polite downloader that keeps dated local copies
3. Cleaning and validation with clear reports of missing data
4. SQLite database with the FHI programmes
5. PDF extraction for profiles and grade statistics
6. Study plans for the 8 bachelor and master programmes, linked to subjects
7. Tests, plus a short data report

**Done when** these are correct when compared with the website: 11 programmes, 311 subjects, the full plan of one programme checked line by line, and every study plan adding up to its official total (180, 240 or 120).

Phase 1 needs no API keys and costs nothing.

## 9. Your machine

- `uv`, Git, Python 3.13 and Node are installed.
- Docker Desktop must be running for Qdrant, from phase 2 on.
- The GitHub CLI is installed, so Claude can open pull requests.

## 10. Repository and way of working

- **One repository** for the whole project, in this folder.
- **Private at first, public since the end of December 2026.** The data stays in a private repository, see [The online version](12-online.md).
- **One branch and pull request per piece of work.** Claude commits and pushes, you review and merge. `main` always works.
- **Never committed:** `.env`, downloaded data, the database.
- **Side questions** go to a side chat (`Ctrl+;` or `/btw`), so this conversation stays on the project.
