# How the app works

*27 December 2026. The whole picture in five diagrams. Each phase has its own guide with more detail.*

The main idea: **the model never answers from memory.** Our code finds the facts, the model only
decides what to look up and writes the answer in Slovak.

## 1. The big picture

The project has two halves. **Preparing** runs once, when the data changes. **Answering** runs for
every question.

```mermaid
flowchart TB
    subgraph answer["Answering: every question"]
        visitor(["Applicant"]) --> web["app/<br/>Streamlit page"]
        web --> agent["agent/advisor.py<br/>LangChain agent"]
        agent <--> tools["agent/tools.py<br/>9 tools"]
    end
    agent <--> claude{{"Claude Haiku 5.5<br/>Anthropic"}}

    subgraph stores["Our data"]
        sqlite[("SQLite<br/>exact facts")]
        qdrant[("Qdrant<br/>search by meaning")]
    end
    web -- "tables" --> sqlite
    tools -- "7 tools" --> sqlite
    tools -- "search" --> qdrant

    subgraph prepare["Preparing: when the data changes"]
        ingest["ingest/<br/>download, clean, check"]
        index["rag/index.py<br/>texts to vectors"]
        sites["University websites<br/>JSON and PDF"]
    end
    sqlite ~~~ ingest
    qdrant ~~~ index
    ingest -- "fills" --> sqlite
    index -- "fills" --> qdrant
    sites --> ingest
    ingest --> index
```

| Part | Where it runs | Paid |
|---|---|---|
| Streamlit page, agent, tools, SQLite | In one Python program on your computer | No |
| Qdrant | In Docker on your computer | No |
| Claude Haiku 5.5, which decides and writes | Anthropic | About $0.0015 per answer |
| `text-embedding-3-large`, which turns text into numbers | OpenAI | A tiny part of an answer |

To search in Qdrant, the question itself is first turned into numbers by the same OpenAI model as the
texts. Only then can they be compared.

The [online version](12-online.md) is the same program. Only Qdrant is different: without Docker, its
library reads the vectors from files.

There are two databases because they answer different questions. **SQLite** is exact: "how many
credits is Matematika I?" **Qdrant** finds similar meaning: "something about hackers" leads to
information security, although the word is not there.

The pages Študijné programy and Porovnanie go from Streamlit straight to SQLite. No model is involved.

## 2. What happens with one question

Example: *"Kde je najmenej matematiky?"*

```mermaid
sequenceDiagram
    actor U as Applicant
    participant S as Streamlit<br/>app/chat.py
    participant A as Agent<br/>agent/advisor.py
    participant C as Claude Haiku
    participant T as Tool<br/>agent/tools.py
    participant D as SQLite

    U->>S: Kde je najmenej matematiky?
    S->>A: reply(question, thread)
    A->>C: instructions, conversation, list of tools
    C-->>A: please run compare_programmes(matematika)
    A-->>S: progress: Porovnávam programy…
    A->>T: runs the tool
    T->>D: SQL query
    D-->>T: credits of each programme
    T-->>A: text with labels such as [bUC_22/compare]
    A->>C: the same conversation and the result
    C-->>A: answer in Slovak with labels
    A->>A: labels become [1], [2] and made-up ones are removed
    A-->>S: final text and sources
    S-->>U: answer with links
```

Claude **cannot reach our database**. It only writes which tool it wants, and our program runs it.
This makes the app safe and testable: the model can do nothing except call these eight functions.

## 3. The agent

An agent is a model in a loop. It can call several tools, one after another, until it knows enough.

```mermaid
flowchart LR
    question(["Question"]) --> model{"Claude:<br/>do I know enough?"}
    model -- "no, look it up" --> tools["Run the tool"]
    tools -- "result" --> model
    model -- "yes" --> done(["Answer"])
    memory[("Memory<br/>of the conversation")] <--> model
```

- **LangChain** provides the loop (`create_agent`) and connects Claude, OpenAI and Qdrant.
- **LangGraph** is what the loop runs on. It also stores the conversation, in the program's memory
  only, so it is lost when the program stops.
- **Limits:** at most 8 calls of the model per question. Texts looked up for earlier questions are
  not sent again, which keeps the price low.

| Tool | Answers questions like | Reads |
|---|---|---|
| `search` | Where will I learn about AI? | Qdrant |
| `get_subject` | How many credits, who teaches it, how do students do? | SQLite |
| `get_programme` | What awaits me there, how do I get in? | SQLite |
| `compare_programmes` | Where is the most maths? | SQLite |
| `compare_by_name` | Where are the most databases? | SQLite |
| `get_subjects_in_english` | What is taught in English? | SQLite |
| `get_failure_rates` | Where do students fail most? | SQLite |
| `get_subjects_by_teacher` | What does this teacher teach? | SQLite |
| `get_faculty_info` | When do I apply, what does a dormitory cost? | SQLite |

Eight tools of nine are ordinary SQL. RAG is only `search`: find similar texts, give them to the model.

## 4. How the data gets in

```mermaid
flowchart LR
    json["Catalogue<br/>JSON"] --> clean
    sheets["Information sheets<br/>PDF: grades"] --> clean
    plans["Study plans<br/>PDF"] --> clean
    profiles["Programme descriptions<br/>PDF"] --> clean
    toml["study_plans.toml<br/>our decisions"] --> clean
    info["faculty_info.toml<br/>admission, dates, dormitories"] --> clean
    clean["build<br/>clean and check"] --> db[("SQLite")]
    clean --> report["data-report.md<br/>problems to look at"]
    db --> tag["tag<br/>Jev scores 8 topics"]
    tag --> topics["subject_topics.json"]
    topics --> clean
    db --> docs["rag/documents.py<br/>388 texts"]
    docs --> embed["index<br/>OpenAI embeddings"]
    embed --> qdrant[("Qdrant")]
```

The labels `build`, `tag` and `index` are commands: `uv run study-advisor build`. Only new or changed
texts are scored and embedded, so nothing is paid for twice.

## 5. How we know that it works

```mermaid
flowchart LR
    questions["105 questions<br/>evals/questions.toml"] --> advisor["The real advisor"]
    advisor --> judge["Judge: Jev"]
    judge -- "not sure" --> sonnet["Claude Sonnet 5.6"]
    judge --> result["evals/results/<br/>compared with the last run"]
    sonnet --> result
```

| | Ordinary tests | Evaluation |
|---|---|---|
| Command | `uv run pytest` | `uv run study-advisor eval` |
| Checks | Our code: right numbers, no crashes | The answers: are they correct? |
| Uses a model | No, a made-up one stands in | Yes |
| Cost | Free | About $0.27 |
| When | After every change | After changes of prompt, search or model |

The judge compares each answer with the expected one. Claude Haiku also checks whether the answer is
supported by its sources.

With `--trace`, a command-line question also appears in LangSmith, where every step can be seen.

## Where to find it in the code

| Folder in `src/study_advisor/` | Purpose | Start reading at |
|---|---|---|
| `app/` | Web page | `chat.py` |
| `agent/` | The advisor: instructions, loop, tools | `advisor.py`, then `tools.py` and `facts.py` |
| `rag/` | Texts, embeddings, search | `documents.py`, then `with_langchain.py` |
| `ingest/` | From downloads to SQLite | `pipeline.py` |
| `enrich/` | Topics of subjects | `topics.py` |
| `evaluation/` | Scoring of answers | `run.py` |
| `online.py` | Sends the data to the online version | |
| `settings.py` | Names of models, keys from `.env` | |

The model is chosen in one line of `settings.py` and created in `chat_model()` in
`rag/with_langchain.py`.
