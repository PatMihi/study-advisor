# Basic RAG: how it works and where it fails

*22 December 2026. Phase 2.*

> This describes the first version. [Better search](05-better-search.md) explains what changed later.

RAG (retrieval-augmented generation) means: find the relevant texts first, then let the LLM answer
from them. The model does not need to know the faculty, and every claim can point to a source.

## The steps

Preparation, `study-advisor index`:

1. **Documents** ([documents.py](../src/study_advisor/rag/documents.py)). Database rows become 382 texts: 295 subjects and 87 pieces of programme descriptions.
2. **Embedding** ([index.py](../src/study_advisor/rag/index.py)). OpenAI turns each text into 1,536 numbers. Similar meaning gives similar numbers.
3. **Storage**. Qdrant keeps the numbers, the text and its metadata.

For every question, `study-advisor ask`:

1. **Embed the question** with the same model.
2. **Search**: Qdrant returns the 6 nearest documents.
3. **Prompt**: the documents and the question go into one message, with rules on how to answer.
4. **Answer**: Claude Haiku 5.5 writes it in Slovak, with source numbers.

## By hand and with LangChain

Read [by_hand.py](../src/study_advisor/rag/by_hand.py) first, then
[with_langchain.py](../src/study_advisor/rag/with_langchain.py). They share the index and the
[prompt](../src/study_advisor/rag/prompt.py).

| | By hand | LangChain |
|---|---|---|
| Embed and search | Two calls | One: `similarity_search_with_score` |
| Ask the model | Anthropic's own library | `ChatAnthropic.invoke` |
| Change the provider | Rewrite the call | Change the class |
| See each step | Print it yourself | Recorded in LangSmith with `--trace` |
| Dependencies | Fewer, nothing hidden | More, and some behaviour is hidden |

For something this simple, LangChain saves little code. It should pay off with the agent in phase 5.

## Choices worth knowing

- **Whole subjects, not small pieces.** Most are about 1,000 tokens or less. Splitting would separate a subject's name from its content.
- **Facts are part of the text.** Credits and semesters come from SQLite when the text is built, so the model reads them and does not guess.
- **Only changes are paid for.** Each document has a fingerprint, so a second `index` run costs nothing.
- **Scores are only relative.** The dormitory question, which has no answer in the data, scored 0.49. The short query "umelá inteligencia" scored only 0.32 for exactly the right subject. A fixed cut-off would therefore be unreliable, and the prompt has to allow "I don't know".

## What the first questions showed

Nine questions, read by hand and partly checked against the database. This is a first look, not an evaluation.

| Question | Result |
|---|---|
| Credits and semester of Machine learning | Correct |
| Where do I learn Python? | Good, with bachelor and master subjects separated |
| Cybersecurity, typed without diacritics | Good, found the right subjects |
| What does an actuarial graduate do? | Good |
| Admission to hospodárska informatika | Good, but the right text was only the sixth of six |
| Dormitory fees | Correctly says it does not know |
| Which bachelor programme has the most maths? | **Cannot answer**; it saw 6 texts out of 382 |
| I dislike maths, which programme? | **Weak**; it missed that two of its three programmes also have Matematika I |
| Compulsory subjects in year 1 of data science | **Wrong** |

The last one matters most. It named Ekonometria I and II, which the study plan puts in year 3, and
missed Matematika I and Algoritmy a programovanie I. Search finds texts that *sound* related. It
cannot list, count or compare. A better prompt or model would not fix this, because the right data
never reached the model.

What follows from it:

- **Lists, totals and comparisons** need database tools: phase 5.
- **Near-duplicates** crowd the results. Three versions of Matematika II took three of six places: phase 4.
- **Better or worse** needs a fixed set of questions, not impressions: phase 3.

## Docker in five minutes

Docker runs a program in a closed box, so nothing is installed on Windows itself.

- **Image**: the packaged program, here `qdrant/qdrant`.
- **Container**: a running copy of an image.
- **Volume**: storage outside the container, so data survives when the container is replaced.
- **[docker-compose.yml](../docker-compose.yml)**: the settings, so that starting needs one short command.

| Command | What it does |
|---|---|
| `docker compose up -d` | Start Qdrant in the background |
| `docker compose ps` | Is it running? |
| `docker compose logs` | What does it say? |
| `docker compose stop` | Stop it and keep the data |
| `docker compose down` | Remove the container and keep the data |
| `docker compose down -v` | Also **delete the data**; `study-advisor index` rebuilds it for about $0.05 |

Qdrant starts again together with Docker Desktop, unless you stopped it. Its dashboard is at
<http://localhost:6333/dashboard>: open the collection `fhi` to browse the documents.

## Try it

```powershell
uv run study-advisor search "umelá inteligencia"
uv run study-advisor ask "Kde sa naučím programovať v Pythone?" --engine hand
```

Small experiments that teach a lot: change `TOP_K` in `prompt.py` to 2 and then 15, or remove a rule
from the prompt, and ask the same question again.
