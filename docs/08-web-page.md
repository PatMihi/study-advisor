# The web page

*26 December 2026. Phase 7. Builds on [the agent](06-agent.md) and [topics](07-topics.md).*

```powershell
docker compose up -d
uv run study-advisor web
```

The page opens at http://localhost:8501, only on this computer. The first start takes about ten
seconds, because the libraries are large.

| Page | What it shows | Cost |
|---|---|---|
| Poradca | The conversation, with example questions, progress and links to sources | About $0.0015 per answer |
| Študijné programy | Study plan by semester, subjects to choose from, topics | Free |
| Porovnanie | Programmes sorted by a topic that you pick | Free |

The last two read the database directly. A table that is always the same needs no model: it is faster,
free and cannot be made up. This is also why the study plan is a table here and not in the chat.

## How it works

The page is written in **Streamlit**: ordinary Python, without HTML or JavaScript. After every click
it runs the page's code again from the top. Whatever should last, such as the conversation, is kept in
`st.session_state`, separately for each visitor.

| File in `app/` | Purpose |
|---|---|
| `main.py` | Menu and the note about the project |
| `chat.py` | Conversation |
| `programmes.py`, `comparison.py` | Tables |
| `data.py` | Database queries for the tables |

The agent stayed the same. Only `advisor.reply` learned to report progress while it works:

- **Steps.** "Porovnávam programy podľa tém…" appears when a tool is called.
- **Text as it is written.** Labels of sources such as [IIA21130] are hidden meanwhile. They get
  their numbers once the answer is complete.

## Decisions

- **Local only.** The page has no login and each answer costs money, so it should not simply be put on
  the internet. One conversation is limited to 30 questions of 500 characters, but a visitor can start
  another. A public version needs a daily limit on spending first.
- **The visitor is told** that it is an unofficial project, that the answers come from artificial
  intelligence, and that questions go to Anthropic and OpenAI, so no personal data should be written.
- **Errors** show a short message. The reason is in the terminal.
- **Conversations are not stored.** They disappear when the program stops.

## Tests

`tests/test_app.py` runs the pages without a browser and with a made-up advisor, so it is free. The
page was also tried in a real browser, on a computer and at the size of a phone.

Trying it also showed three weak spots of the advisor, now fixed: internal codes such as bDSE_22 in
sentences, a list of only optional subjects when all were meant, and a short reply such as "skôr
bakalárske" that led it away from the original question. The full test gives 83 of 85, and the
control group 15 of 15. The two others are incomplete rather than wrong.
