# Admission, dates, dormitories: facts that go out of date

*28 December 2026, phase 10 of the [next steps](10-next-steps.md).*

The advisor now answers "Dokedy si mám podať prihlášku?", "Koľko stojí internát?" or "Ako vyzerajú
štátnice?". It used to have only the programme catalogue.

## What the sources showed

| Found | What we did |
|---|---|
| The catalogue describes admission in 2021/2022: a motivation letter for master's programmes, 50 % from each test for accounting | The rules for 2027/2028 replace it. Master's applicants are chosen by their grades |
| The admission dates on the web page are only in a picture | Written down by hand and checked against the official document |
| The Q&A page has examples from 2017/2018 and an older application period | Only what still agrees with the new rules |
| The Q&A says that everyone has two foreign languages; the plan of Hospodárska informatika has one | The study plan decides |
| Schedules for dormitories in 2027/2028 do not exist yet | The dates for 2026/2027, marked as past |
| State exams have long pages with dates and questions for each programme | A short general text and links |

Left out: study advisers (names only), the faculty profile (too general), topics and dates of theses.

## How it works

```mermaid
flowchart LR
    pages["Web pages, PDFs,<br/>pictures"] -- "shortened by Claude,<br/>reviewed by a person" --> toml["curated/<br/>faculty_info.toml"]
    toml -- "build" --> db[("SQLite<br/>info, deadline")]
    db --> tool["get_faculty_info<br/>one topic at once"]
    db --> admission["get_programme<br/>part admission"]
    db -- "index" --> qdrant[("Qdrant")]
```

- **No chunking.** There are about 20 short texts. Each makes sense alone, so each is one document.
- **Mostly no search either.** The model picks one of a few topics and gets all of its texts. With so few,
  that is more reliable than similarity. The texts are in Qdrant too, in case the model searches.
- **Code compares dates, not the model.** The tool returns "ešte len bude, dní do začiatku: 4" or
  "UŽ UPLYNULO". Models make mistakes when they count days, and do not know today's date.
- **Links are checked.** The answer may contain only addresses that a tool returned. Others are removed
  before anybody sees them.

## Every year

Around November, when the faculty publishes the new rules, and in spring for dormitories:

1. Save the new page or document to `data/inbox/`.
2. Change `curated/faculty_info.toml`, also `valid` and `copied`, and the dates in the side menu
   (`ABOUT` in `app/main.py`).
3. Run `build`, `index` and the evaluation of `info` questions (`--only info`), then `publish`.

If nobody does it, the advisor says that the dates have passed. It does not present them as valid.
