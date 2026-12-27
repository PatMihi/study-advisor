# Automatic checks on GitHub

*27 December 2026. Phase 8.*

Until now, tests ran only when somebody remembered to run them on this computer. Now GitHub runs them
for every pull request. This is called **CI**, continuous integration, and GitHub's tool for it is
**GitHub Actions**.

## What happens

1. You open a pull request or push to it.
2. GitHub reads `.github/workflows/checks.yml` and starts a clean Linux computer.
3. The computer gets the code, installs exactly the versions from `uv.lock` and runs the checks.
4. The pull request shows a green tick or a red cross. "Details" opens the full output.
5. The computer is deleted.

| Step | Finds |
|---|---|
| `uv sync --locked` | Dependencies that were changed without updating `uv.lock` |
| `ruff check` | Unused code, common mistakes |
| `ruff format --check` | Files that are not formatted |
| `pytest` | Code that no longer does what it should |

A clean computer is the point. It shows whether the project works for somebody else, not only here.

## What it costs

Nothing. There are two separate things:

- **The computer.** GitHub gives a private repository $12 of computing a month, which is about 2,000
  minutes. One run takes a minute or two. Without a payment card on the account, GitHub stops at the
  limit instead of charging.
- **The models.** The tests do not call any. A made-up model with prepared answers stands in, and there
  are no API keys on GitHub, so a mistake cannot cost anything either.

The evaluation with real answers ($0.27) stays manual on purpose.

## What it does not check

Downloaded data is not in the repository, so 66 tests that need it are skipped there and 44 run.
Before a pull request, all 110 still have to pass on this computer. Many of the skipped ones only check
that a test question refers to something that exists in the data.

A red cross does not block merging either. On a private repository, that rule needs a paid plan.

## Words in the file

| Word | Meaning |
|---|---|
| `on` | When to run |
| `permissions` | What the run may do: only read the code |
| `jobs`, `steps` | One computer and the commands that run on it, in order |
| `uses` | A ready-made step by somebody else, called an action |
| `run` | An ordinary command |

Each action has a long number after `@`. It means one exact version. A name such as `v7` could later
point to different, even harmful code.

## Try it

On a new branch, change an expected number in a test, push and open a pull request. The cross appears
within a few minutes, and "Details" shows which test failed. Then close it without merging.
