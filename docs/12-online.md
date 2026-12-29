# The online version

*Phase 9, updated on 29 December 2026. The app on Streamlit Community Cloud, with public code and
private data.*

## How the data gets there

Code comes from this public repository. The data stays private, so it travels separately:

```mermaid
flowchart LR
    pc["This computer<br/>SQLite and Qdrant"] -- "study-advisor publish" --> release["Private repository study-advisor-data<br/>release with bundle.zip, 8 MB"]
    release -- "at start, with a token" --> server["Streamlit Cloud"]
    main["Public repository study-advisor<br/>branch main"] -- "after each merge" --> server
    server --> models{{"Anthropic and OpenAI"}}
```

This is the usual way: **code in git, data in separate storage, keys in the settings of the server.**

- A **release** is a page on GitHub with files attached to a project. Whoever cannot see the
  repository cannot see the file.
- A **token** is a password for programs. Ours can only read, and only the repository with the data.
- Streamlit itself has no access to private repositories. It needs none, because the code is public.
- On AWS the storage would be S3, but the idea is the same.

The server has no Docker. The Qdrant library reads the vectors from files itself, which is enough for
388 texts. For 50 test questions it found the same texts in the same order as Qdrant in Docker.

`publish` refuses to run when the repository with the data is not private. **Never attach the data to a
release of the public repository.**

## Setting it up, once

### 1. Separate API keys

Keys used only online can be switched off without breaking anything on this computer.

- **Anthropic:** in the [Console](https://platform.claude.com), create a workspace `online`, give it a
  low monthly spending limit, for example $3, and create a key in it.
- **OpenAI:** in the [dashboard](https://platform.openai.com), create a project `online` and a key in
  it. Check that automatic top-up is off, so that the paid credit is the most you can lose.

### 2. Token for the data

On GitHub: your picture > Settings > Developer settings > Personal access tokens > Fine-grained tokens
> Generate new token.

- Repository access: **Only select repositories**, `study-advisor-data`
- Permissions: **Contents: Read-only**, nothing else
- Expiration: for example 90 days. Afterwards the app cannot start until you make a new one.

### 3. Streamlit

1. Sign in at [share.streamlit.io](https://share.streamlit.io) and connect GitHub.
2. Do not use "Connect here" under Settings > Linked accounts > Source control. It would give Streamlit
   access to all your private repositories.
3. Create app > "Yup, I have an app". Repository `PatMihi/study-advisor`, branch `main`, file
   `streamlit_app.py`.
4. Advanced settings: Python **3.13**. It cannot be changed later. Paste this into Secrets, with your
   values, and save:

   ```toml
   ANTHROPIC_API_KEY = "..."
   OPENAI_API_KEY = "..."
   DATA_TOKEN = "..."
   ```

5. Deploy. The first start takes a few minutes.
6. **Straight away**, in the settings of the app, under Sharing, choose who can view it. An app from a
   public repository starts open to everyone. For a private one, choose only specific people and add
   their e-mails.

Never send the keys in a chat, also not to Claude. They belong only into the Secrets field.

## Everyday use

| When | What to do |
|---|---|
| Code changed | Nothing, the app updates itself after a merge |
| Data changed (`build`, `index`) | `uv run study-advisor publish`, then Reboot in the menu of the app |
| The app sleeps after 12 hours without visitors | The visitor clicks to wake it |
| Something is wrong | "Manage app" shows the log |

## What protects the money

1. While the app is private, only invited people can open it.
2. One conversation has at most 30 questions of 500 characters.
3. All visitors together can spend $0.30 a day, about 200 answers. Then the chat closes until tomorrow;
   the tables still work. Add `DAILY_LIMIT = "0.50"` to Secrets to change it. The sum starts again
   when the app restarts.
4. The limits at Anthropic and OpenAI, which hold even if our code has a mistake.

## What to know before sharing it

- The app runs in the United States, and questions go to Anthropic and OpenAI. The page asks visitors
  not to write personal data.
- We do not store conversations.
