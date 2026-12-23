# Better search

*23 December 2026. Phase 4.*

The first version answered 40 of 61 test questions correctly. This one answers 53 of 62.

| | Before | After |
|---|---|---|
| Correct | 40 of 61 | 53 of 62 |
| "I don't know" to a question we have data for | 14 | 2 |
| Wrong | 3 | 3 |
| Control group correct | 7 of 12 | 12 of 12 |
| Search found what was needed | 74% | 96% |
| Cost of one answer | about $0.001 | about $0.002 |

One of the wrong answers is a harder question that was added during this phase. On the 61 questions
both versions answered, the result is 40 against 53.

## The control group

If you tune a search on some questions, it gets better at *those questions*. So the 12 questions
whose id starts with `held-` were written before any experiment and are never used for tuning. They
improved too, which suggests that the changes help in general.

One of them did reveal a mistake in our texts: Spanish was described as compulsory, because the
catalogue lists all languages that way. That was corrected, since it was a wrong fact.

## What changed

1. **Overviews** ([documents.py](../src/study_advisor/rag/documents.py)). Each programme has one text with its whole study plan, and one more text lists all programmes. They are written from the database, without an LLM. A question about a whole programme had no text that could answer it before.
2. **Failure rates** are now in the text of each subject that has them.
3. **A larger embedding model**, `text-embedding-3-large`. This helped the search most.
4. **Ten texts instead of six, at most two with the same title** (`varied` in [prompt.py](../src/study_advisor/rag/prompt.py)). Pieces of one long description no longer fill all the places.
5. **Two new rules in the prompt**: overviews may be treated as complete, and every recommended subject comes with its programme and level.

## What was compared

Share of the needed texts that the search found, with the overviews already added. "Tuning" is 34
questions, "control" is 12:

| Search | Texts | Tuning | Control |
|---|---|---|---|
| Small model | 6 | 78% | 75% |
| Small model, max. 2 per title | 10 | 81% | 75% |
| Large model | 6 | 88% | 100% |
| Large model, max. 2 per title | 6 | 91% | 100% |
| **Large model, max. 2 per title** | **10** | **100%** | **100%** |
| Large model with keyword search | 6 | 97% | 100% |
| Large model with keyword search | 8 | 100% | 100% |

The experiment used exact search in memory. In the application one text (`prog-master-exam`) falls
just outside the first ten, so the evaluation shows slightly less than 100%.

**Keyword search was left out.** It compares words instead of meaning, and combining both is called
*hybrid search*. It reaches the same result with 8 texts instead of 10, which saves a fraction of a
cent. In return it needs its own handling of Slovak word endings, in both versions of the RAG. It is
worth another look if the data grows.

## Gemini's free tier

The key works and the project is on the free tier. Google refuses the paid models with a "free tier"
quota error, so nothing can be charged by accident.

**As the embedding model** (`gemini-embedding-2`), it puts the right text higher. The rank score is
1.00 when the first useful text is always first:

| Model, max. 2 per title | Found with 6 texts | Found with 10 texts | Rank score, tuning | Rank score, control |
|---|---|---|---|---|
| OpenAI large | 91% | 100% | 0.80 | 0.81 |
| Gemini | 94% | 100% | 0.90 | 1.00 |

With ten texts both find everything, so the answers would probably not change much. The free limit of
tokens per minute makes a full index take more than ten minutes instead of one. OpenAI therefore
stays for now. Gemini is the first candidate if we want fewer texts per answer. An application for
people in the EU needs Google's paid tier.

**As the judge**, the good free models (Gemini 3.6 Flash and Gemini 4 Hydrogen) allow 20 requests per
day. One evaluation needs 62, so they cannot replace Sonnet for free.

## What still fails

| Problem | Example | Plan |
|---|---|---|
| Short questions about whole programmes | "Kde budem mať najmenej programovania?" finds single programming subjects, not overviews. With the word "bakalárskom" it works | Phase 5 |
| Comparing all programmes | The answer about maths missed data science, because its overview was not among the ten texts | Phase 5 |
| Exact figure for one version of a subject | Failure rate of Matematika I came from the wrong programme | Phase 5 |
| A third version of a subject is hidden | Matematika II exists in three versions; the limit of two per title drops the one for data science | Phase 5 |
| Asking back | "Ktorý stupeň ťa zaujíma?" | Phase 5, conversation |

They share a cause: search returns *similar* texts, while these questions need *all* or *exactly
one*. The agent in phase 5 can ask the database instead.
