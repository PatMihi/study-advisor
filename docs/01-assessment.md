# EUBA study advisor: feasibility assessment

*22 December 2026. High-level assessment from before the first line of code. Section 3 was updated on
29 December 2026, when the code became public.*

## 1. Summary

- **Feasible: yes.** The data is rich, small and already structured.
- **Cost: about $3–6 in total** for the whole learning project, and under $10 with generous experimenting. Loading the data costs cents.
- **Legal:** the code can be public, the copied data stays private (section 3).
- **Main design point:** this should not be a pure RAG project. "Which subjects are in programme X?" is a database question, while "what would suit me if I like Y?" is a semantic one. The assistant needs both, and that is what makes it a good way to learn agents.
- **Start with one faculty (FHI):** 11 programmes and 311 subjects.

## 2. What is on the site

No HTML scraping is needed. The site is a JavaScript app that loads its catalogue from public JSON files:

| File | Contents | Unpacked | Download |
|---|---|---|---|
| `/data/sk/programmes.json` | 115 programmes | 0.6 MB | 0.04 MB |
| `/data/sk/subjects.json` | 3,977 subject–programme rows | 92 MB | 8.9 MB |
| `/data/sk/teachers.json` | 1,397 people | 17 MB | 2.7 MB |

There are equivalent files under `/data/en/`. I have not checked how good the English texts are.

This probably also explains why the site is "wiggly": opening a programme page loads both language versions, over 200 MB of JSON once unpacked. Three file downloads avoid the problem, and are gentler on the server than crawling thousands of pages.

### Size

| | FHI | Whole university |
|---|---|---|
| Programmes with subjects | 11 | 113 |
| Subject rows | 447 | 3,977 |
| Unique subjects | **311** | 2,718 |
| Useful text (goal, outcomes, outline, syllabus) | **~346,000 tokens** | ~3.1 million tokens |
| Median per subject | ~1,000 tokens | ~830 tokens |

Token counts use an OpenAI tokenizer; other providers will differ somewhat.

### What each subject has

- **Facts:** code, credits, semester, year, hours, compulsory or elective, type of completion, teachers.
- **Text:** learning outcomes, outline, syllabus, literature, completion conditions, workload.

### Data problems to handle

1. **Duplicates.** A subject appears once per programme. Embedding every row would fill search results with copies. Store each subject once and link it to its programmes.
2. **Repeated fields.** The same text is stored under up to four names (`syllabus`, `sylabusPredmetu`, `_S_`, and again in `subjectInfoSections`).
3. **Gaps.** 16 FHI subjects have no description, mostly theses and state exams. Only 194 of 311 have a syllabus, but 295 have learning outcomes.
4. **Credits cannot simply be added up.** The catalogue lists every alternative, for example all 18 language courses in Data Science, though a student takes four. The official study plans solve this: they say how many subjects to take from each group. (Bachelor programmes are 180 credits, except bDAK_25, which takes four years and 240 credits.)
5. **Hardly any prerequisites.** The JSON has no such field. The PDF information sheets do, but in the one I checked (bDSE_22) only 1 of 59 subjects fills it in.
6. **Programme descriptions are only in PDFs.** They include graduate profile, careers and admission, and extract cleanly. 10 of 11 FHI programmes have one; bDAK_25 does not. Some are outdated: the bachelor Data Science profile still describes "Manažérske rozhodovanie", the master's one "Operačný výskum a ekonometria", and the doctoral ones "Kvantitatívne metódy v ekonómii".
7. **Possibly out of date.** Everything is labelled 2025–2026, and the files were last changed in August 2026. The assistant should state the year.

## 3. Is it legally OK?

*My reading of the sources, not legal advice.*

**In favour**

- `robots.txt` allows everything, and pages are marked `index,follow`.
- I found no terms of use or data-mining opt-out on `programy.euba.sk`, only "© 2026 EUBA".
- The Slovak Copyright Act (185/2015) allows copying for private non-commercial use (§ 42), and copying for automated data analysis unless expressly reserved (§ 51c).
- § 138(4)(e) extends the data-analysis exception to the separate database right.

**Caution**

- Taking most of a database normally needs its maker's consent (§ 135). The exceptions above are what we rely on, and whether a RAG chatbot counts as "data analysis" is open to argument.
- These exceptions mainly cover *copying*, not republishing texts to the public.
- The catalogue contains personal data (names, e-mails, staff profiles). GDPR's household exemption covers purely personal activity, but not a public app.
- The main site, `euba.sk`, refused my automated request (403), so **I could not check it for general terms**. Please look at its footer in your browser.

**Rules for the project**

1. Download rarely, keep a local copy, and never touch the `/data/admin/` or login paths.
2. Keep teacher names only. Drop e-mails, phones and staff profiles.
3. Link every answer to its source page.
4. The code is public, the downloaded data is not. It is in a separate private repository, and anyone can download their own copy from the source.
5. Say on the page and in the README that the project is not affiliated with the university.

## 4. Proposed approach

```
JSON files → clean and validate → SQLite        (facts)  ─┐
                               → vector store   (meaning) ─┼→ agent with tools → chat
                               → LLM-made tags  (maths, coding…) ─┘
```

| Question | How it is answered |
|---|---|
| "Which subjects are in Data Science?" | SQL query |
| "Who teaches Econometrics?" | SQL query |
| "Where do I learn about neural networks?" | Vector search |
| "Is there a lot of maths in accounting?" | Tags plus SQL, weighted by credits |
| "I like coding but hate accounting. What suits me?" | Agent combining all of these |

**The maths question shows why plain RAG falls short.** Retrieval returns a few similar passages, but the answer needs *every* subject in a programme. The better way is to have an LLM score each subject once (maths 0–5, programming 0–5, and so on) and then calculate.

As a rough check, I counted compulsory credits by subject name only:

| Bachelor programme | Clearly quantitative |
|---|---|
| Data science in economics | 39% |
| Data analytics and controlling | 16% |
| Economic informatics | 13% |
| Accounting | 12% |

Treat these as approximate, given data problem 4 and the crude keyword matching. They do suggest programmes can be told apart.

### Recommended tools

| Part | Choice | Why |
|---|---|---|
| Framework | LangChain 1.x, then LangGraph | `create_agent` is the current standard; LangGraph shows what happens inside |
| Facts | SQLite | Free, simple, one file |
| Vector store | Qdrant, run locally | Free, supports hybrid search, same code works with its free cloud tier |
| Embeddings | Start with OpenAI `text-embedding-3-small` | Very cheap baseline; then compare with Gemini and an open multilingual model |
| Chat model | Claude Haiku 5.5 | Cheap; the model stays swappable to compare providers |
| Tracing and tests | LangSmith | Free tier fits this scale |
| Interface | Streamlit | Quick chat interface in Python |

**You don't need everything you have.** Pinecone would also work, and swapping it in is a good exercise, but local is easier to learn with. Tavily only becomes useful if you add outside information, such as job prospects. OpenRouter is handy for comparing models.

## 5. Costs

Prices checked on 22 December 2026, per million tokens:

| Model | Input | Output |
|---|---|---|
| OpenAI `text-embedding-3-small` | $0.02 | – |
| Gemini `gemini-embedding-001` | $0.15 (free tier available) | – |
| Claude Haiku 5.5 (prompts up to 100k tokens) | $0.10 | $0.50 |
| OpenAI `gpt-6-luna` | $0.10 | $0.50 |
| Claude Sonnet 5.6 | $2 | $10 |

Estimates:

| Activity | Assumption | Cost |
|---|---|---|
| Embed FHI once | 346k tokens | under $0.01 |
| Embed the whole university once | 3.1M tokens | ~$0.06 |
| Tag all FHI subjects | 1,500 tokens in, 300 out each | ~$0.10 |
| One chat question, Haiku | 12k in, 800 out, over several calls | ~$0.002 |
| Same question, Sonnet | same | ~$0.03 |
| 1,000 questions in development, Haiku | | ~$1.60 |
| One 50-question test run judged by Sonnet | 3k in, 300 out each | ~$0.45 |

Repeated test runs with a strong judge are the largest cost, so use a cheap judge daily and Sonnet for milestones. Set a spending limit with each provider before starting.

**Free tiers, as listed**

- **LangSmith:** 5,000 traces a month, kept 14 days.
- **Pinecone:** 2 GB, 5 indexes, US region only.
- **Qdrant Cloud:** 1 GB RAM, 4 GB disk.
- **Tavily:** 1,000 credits a month.
- **OpenRouter free models:** 50 requests a day, or 1,000 once you have bought 10 credits.
- **Google Gemini:** free use is fine for local learning. Its terms require the **paid** service for apps offered to users in the EEA, so a public demo could not run on the free tier.

## 6. Roadmap

Each phase ends with something that works and teaches one main idea.

| Phase | Build | Learn |
|---|---|---|
| 1. Data | Download, clean, remove duplicates, load SQLite | Data modelling, validation |
| 2. Basic RAG | Embeddings, search, answers with sources; first without a framework, then in LangChain | What RAG really does |
| 3. Testing | 30–50 questions with known answers, scored automatically | Evaluation, LangSmith |
| 4. Better search | Hybrid search, reranking, embedding comparison | Measuring improvements |
| 5. Agent | SQL, search and programme comparison tools | Tool use, LangGraph |
| 6. Advisor | Asks about interests, remembers them, compares programmes | Memory, conversation design |
| 7. Showcase | All faculties, interface, README with results, maybe hosting | Presenting a project |

Testing comes early on purpose. Without it you cannot tell whether a change helped, and measured results are what will make the project stand out.

## 7. Ideas that could improve it

1. **Compare approaches openly.** Publish a table of plain RAG vs hybrid vs agent on the same questions. This is the strongest showcase element.
2. **Slovak as a real challenge.** Inflection and diacritics make search harder. Which embedding model handles Slovak best is worth finding out.
3. **Honest advice.** Have it explain trade-offs and say "the data doesn't say" instead of naming one "best" programme.
4. **Programme comparison view.** Maths, coding, economics and languages side by side, from the same tags.
5. **MCP server.** Expose the tools so that Claude Desktop, for example, can use your catalogue. Small effort, current technique.
6. **Track yearly changes.** Compare the catalogue when a new academic year appears.

I would skip fine-tuning, multi-agent setups and graph databases for now. They add complexity that this data does not need.

## 8. Main risks

| Risk | Response |
|---|---|
| Site changes or disappears | Keep a dated local copy |
| Invented subjects or credits | Facts come only from SQL; answers cite sources; tests check it |
| LLM tags are wrong | Check about 30 by hand before relying on them |
| Weak Slovak search | Compare embedding models in phase 4 |
| Costs creep up | Spending limits, cheap default model, cached results |

## 9. Decisions (22 December 2026)

1. **Scope:** FHI only. Other faculties were planned for phase 7 and later dropped.
2. **Language:** the assistant answers in Slovak only.
3. **Way of working:** Claude writes the code; you review, ask for explanations and make small changes. Tooling such as skills or MCP servers is proposed first and added only once approved.
4. **Audience:** applicants choosing a programme.

Next: [technical plan](02-technical-plan.md).

## Sources

- Site: [robots.txt](https://programy.euba.sk/robots.txt), [FHI page](https://programy.euba.sk/fakulta/fakulta-hospodarskej-informatiky/)
- Law: [Act 185/2015, version from 1 September 2026](https://static.slov-lex.sk/static/SK/ZZ/2015/185/20260901.portal)
- Prices: [OpenAI](https://developers.openai.com/api/docs/pricing), [Claude](https://platform.claude.com/docs/en/about-claude/pricing), [Gemini](https://aistudio.google.com/docs/pricing), [Gemini terms](https://aistudio.google.com/docs/terms)
- Free tiers: [Pinecone](https://www.pinecone.io/pricing/), [LangSmith](https://www.langchain.com/pricing), [Tavily](https://www.tavily.com/pricing), [Qdrant](https://qdrant.tech/pricing/), [OpenRouter](https://openrouter.ai/docs/api/reference/limits)
- Framework: [LangChain v1 release notes](https://docs.langchain.com/oss/python/releases/langchain-v1/index.html), [LangGraph agentic RAG tutorial](https://docs.langchain.com/oss/python/langgraph/agentic-rag)
