# Topics: what subjects are really about

*26 December 2026. Phase 6. Builds on [the agent](06-agent.md).*

Until now the advisor compared programmes by words in the names of subjects. "Softvérové nástroje
analýzy dát" teaches Python and R, but has no word about programming in its name. "Optimálne
programovanie" has one, and is mathematics. Now every subject has a score from 0 to 3 for eight
topics, so the comparison follows the content.

## Which model should score?

A person scored 30 subjects first, without seeing any model's answer. Then two models scored the
same 30.

| | Jev | Claude Haiku 5.5 |
|---|---|---|
| Agreement on important topics (F1) | **0.84** | 0.77 to 0.81 |
| Exactly the same score | 72% | 74 to 78% |
| Off by 2 or more, of 240 | **8 to 9** | 14 to 16 |
| Price for the 30 subjects | $0.003 | $0.013 |

**F1** looks only at topics that the person or the model scored 2 or 3. Plain agreement would
mislead: most scores are 0, so a model that always answers 0 would look good.

Each model was run two or three times; Haiku changes its mind a little more. Jev was chosen, but
the difference is small. Haiku gave a 2 too easily, for example artificial intelligence for a first
programming course. Jev also returns scores such as 1.7, which means "between 1 and 2".

**How far to trust this.** The descriptions of three topics were made stricter once, after the first
comparison. Jev was ahead before that as well (0.82 to 0.76 and 0.78). But the final numbers were
measured on the same 30 subjects, so on new subjects they may be a little lower. The test is also
small, and one person's view of a subject is not the only correct one.

## Decisions

- **Topics are not boxes.** Insurance mathematics is a 3 for mathematics and a 3 for finance and
  insurance. Shares of a programme therefore add up to more than 100%.
- **Languages are a topic of their own**, only for subjects that teach a language. Their credits come
  from the study plan. The person's sheet had no such column; its one language course counts as a 3.
- **"Taught in English" is not a topic but a fact.** The information sheets state the language, so no
  model is needed. This answers "odborné predmety po anglicky", which used to be a matter of luck.
- **Placements, thesis seminars and state exams are left out.** Their descriptions repeat everything
  the programme teaches. The 70 credits of placements in dátová analytika a kontroling made it look
  like the most statistical programme of all.
- **Scores are kept in git**, in `curated/subject_topics.json`. Building the database stays free, and
  a change of any score is visible in a pull request. Only new or changed subjects are scored again.

## What the advisor can do now

| Tool | What it does |
|---|---|
| `compare_programmes` | Credits of compulsory subjects for a topic, with the subjects by name |
| `compare_by_name` | The old comparison, for narrower things such as taxes |
| `get_subjects_in_english` | Subjects taught in English, without lessons of English |

The topics of each programme are also in the list that the model always sees. This helps most with
vague questions such as "bavia ma čísla": data science and aktuárstvo are now visible from the start.

| Share of all credits | Maths | Statistics | IT | AI | Accounting | Finance |
|---|---|---|---|---|---|---|
| Data science, bachelor | 43% | 24% | 7% | 0% | 7% | 3% |
| Dátová analytika a kontroling | 23% | 17% | 8% | 0% | 15% | 5% |
| Hospodárska informatika | 23% | 9% | 37% | 2% | 3% | 0% |
| Účtovníctvo | 13% | 9% | 0% | 0% | 39% | 10% |
| Aktuárstvo, master | 48% | 25% | 4% | 0% | 8% | 52% |
| Data science, master | 25% | 35% | 15% | 10% | 0% | 5% |
| Informačný manažment, master | 27% | 19% | 42% | 10% | 0% | 0% |
| Účtovníctvo a audítorstvo, master | 0% | 4% | 0% | 0% | 68% | 18% |

## Results

82 of 83 test questions are correct, and the control group has 15 of 15. Nine questions are new, three
of them in the control group. The one miss did not say that there is no separate programme of
mathematics. An instruction was added, and the 28 questions it could affect were then all correct;
the full set was not run again.

Two older expected answers now accept a second number of credits, because "how much maths" can be
counted by name or by topic.

## What is still weak

| Problem | Example | Plan |
|---|---|---|
| A score is an estimate | A topic with a score of 1.4 is not counted, one with 1.5 is | The answer says it is an estimate |
| Optional subjects are only listed | The master's data science has 48 credits to choose, which are in no share | Shares by specialisation, if asked for |
| Two subjects have no description | "Informačné technológie v inteligentných podnikoch I and II" count for no topic | When the catalogue adds them |
| Some advice is illogical | Recommends probability theory to someone who wants less maths | A stronger model for answers could be tried |

## Use it

```powershell
uv run study-advisor tag --check   # compare both models with the person's scores
uv run study-advisor tag           # score new or changed subjects
uv run study-advisor build
uv run study-advisor index
```
