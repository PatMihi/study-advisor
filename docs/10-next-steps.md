# Next steps

*27 December 2026. Continues the [technical plan](02-technical-plan.md), whose seven phases are done.
How the app works now: [How the app works](09-architecture.md). Phase 8 is done, see [Automatic checks](11-automatic-checks.md);
phase 9 is online, see [The online version](12-online.md); phase 10 is done, see
[Admission, dates, dormitories](13-faculty-information.md).*

| Phase | Result | What you learn | Cost |
|---|---|---|---|
| **8. Automatic checks** | Every pull request is tested by GitHub | CI, GitHub Actions | Free |
| **9. Online for invited people** | A link that you can send | Deployment, secrets, spending limits | Hosting free, about $0.15 per 100 answers |
| **10. Questions and deadlines** | The advisor knows the faculty's Q&A and dates | Data that goes out of date | Cents, and one or two evaluations |
| **11. Long documents** | It answers from study rules and similar PDFs | Chunking, measured properly | Cents, and two or three evaluations |
| **12. AWS** | The same app on AWS | Containers, cloud, budgets | About $7 a month while it runs |

Phases 10 and 11 can start as soon as the sources are here, also before phase 9.

## Phase 8: automatic checks

GitHub starts a clean computer for each pull request, installs the project and runs Ruff and pytest.

- **No API keys there,** so the tests cannot cost anything. They use a made-up model.
- **Evaluation stays manual.** It costs $0.27 and is useful only after some changes.
- **Downloaded data is not on GitHub,** so tests that need it are skipped there. They still run
  on your computer.

## Phase 9: online for invited people

[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud) is free and
takes the app from our repository. The app can be open to everyone or only to people invited by e-mail.
It sleeps after 12 hours without visitors and runs in the United States.

The data goes there through a separate private repository, vectors are read from files instead of Docker,
and a daily limit protects the credit. Details and steps: [The online version](12-online.md).

## Phase 10: questions and deadlines

*Done, with one change: the texts are few, so the advisor mostly reads a whole topic instead of
searching. See [Admission, dates, dormitories](13-faculty-information.md).*

**Q&A.** Each question with its answer becomes one document. It is short and makes sense alone, so it
needs no chunking. The visitor's question is similar to the written one, which suits search well.

**Deadlines.** A date must be exact, so it goes to SQLite with its own tool, not to search. Three
things matter more than the technology:

- each date has its academic year and the day when we copied it,
- the advisor knows today's date and says when a deadline has passed,
- the answer always links to the faculty's page.

## Phase 11: long documents

A long PDF has to be split, because one vector cannot describe thirty pages. How to split depends on
the document, so we look first:

| Document | Way to split |
|---|---|
| Rules with articles ("Článok 5") | By article, with the name of the document and article in every piece |
| Text with headings | By heading |
| Text without structure | By length with an overlap, as programme descriptions now |
| Tables, prices, dates | Not at all: into SQLite |

We write test questions first, then compare two ways of splitting by evaluation.

## Phase 12: AWS

A good exercise once the app is stable, and better known to employers than Streamlit Cloud. The
simplest start is **Lightsail**: a small server with 1 GB of memory costs $7 a month, 2 GB costs $12.
App Runner, often recommended for this, no longer accepts new customers.

- Check first which free account it is. New ones get up to $200 in credits and close after 6 months;
  older ones have different rules.
- Set a budget alert before starting anything.
- Turn it off after the exercise if Streamlit Cloud is enough.

## Sources to collect

The faculty's web pages refuse automatic downloads, and we do not work around that. Please save them
by hand:

1. Open the page and print it to PDF (`Ctrl+P`, Save as PDF). If answers open on click, open them
   first, or copy the text into a file.
2. Put it into `data/inbox/`. This folder is not sent to GitHub.
3. Write down the address of the page and the date.

Most useful: Q&A for applicants, admission deadlines and fees, academic calendar, study rules,
scholarships, dormitories, Erasmus. Leave out pages with names and contacts of people.
