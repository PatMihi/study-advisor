"""Command line. Run `uv run study-advisor --help` for the list of commands."""

import argparse
import sys

from study_advisor import config
from study_advisor.ingest import download, pipeline


def _build() -> None:
    problems = pipeline.run(download.latest_snapshot())
    print(f"Database: {config.DB_PATH}\nReport:   {config.REPORT_PATH}")
    if problems:
        print("\nProblems to look at:", *problems, sep="\n- ")
        sys.exit(1)
    print("No problems found.")


def _index() -> None:
    from study_advisor.rag.index import build_index

    result = build_index()
    print(
        f"{result.total} documents: {result.embedded} embedded, {result.removed} removed. "
        f"Cost: ${result.cost:.4f}"
    )


def _search(question: str) -> None:
    from study_advisor.rag.by_hand import retrieve

    for source in retrieve(question)[0]:
        print(f"{source.score:.3f}  {source.code:<12} {source.title}")


def _ask(question: str, engine: str, trace: bool) -> None:
    if engine == "hand":
        from study_advisor.rag import by_hand as rag
    else:
        from study_advisor.rag import with_langchain as rag
        from study_advisor.settings import enable_tracing

        if trace and not enable_tracing():
            print("LANGSMITH_API_KEY is not set, so this run is not traced.", file=sys.stderr)
    result = rag.answer(question)
    print(result.text, "\n\nZdroje:", sep="")
    for number, source in enumerate(result.sources, start=1):
        print(f"[{number}] {source.title}  {source.url}")
    print(f"\n{result.input_tokens} + {result.output_tokens} tokens, ${result.cost:.5f}")


def _eval(args: argparse.Namespace) -> None:
    from study_advisor.evaluation import run
    from study_advisor.evaluation.questions import load
    from study_advisor.rag import by_hand

    questions = load(args.only)
    if not questions:
        sys.exit(f"No question id starts with {args.only!r}")
    if args.search_only:
        rows = run.run_search(questions, by_hand.retrieve)
        for row in rows:
            if row["found"] is not None and row["found"] < 1:
                print(f"{row['id']}: found {row['found']:.0%}")
        print(run.search_summary(rows))
        return

    result = run.run(questions, by_hand.answer, args.note, args.strong_judge)
    print(run.summary(result))
    if args.only:
        print("\nNot saved, because only some of the questions were asked.")
        return
    old = run.latest()
    print(f"\nSaved in {run.save(result)}")
    if old:
        changed = run.changes(old, result)
        print(f"Changed since {old['created']} ({old['note'] or 'no note'}): {len(changed)}")
        print(*changed, sep="\n")
    if args.langsmith:
        from study_advisor.evaluation.langsmith_upload import upload

        print(f"LangSmith: {upload(questions, result)}")


def _rag(args: argparse.Namespace) -> None:
    from qdrant_client.http.exceptions import ResponseHandlingException

    try:
        match args.command:
            case "index":
                _index()
            case "search":
                _search(args.question)
            case "ask":
                _ask(args.question, args.engine, args.trace)
            case "eval":
                _eval(args)
    except ResponseHandlingException:
        sys.exit("Qdrant is not answering. Start Docker Desktop, then: docker compose up -d")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles may not default to UTF-8
    parser = argparse.ArgumentParser(prog="study-advisor")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="download today's copy of the public data")
    commands.add_parser("build", help="build the database and data report from the latest copy")
    commands.add_parser("index", help="embed new or changed documents into Qdrant (paid, cents)")
    search = commands.add_parser("search", help="show what a question finds, without an answer")
    search.add_argument("question")
    ask = commands.add_parser("ask", help="answer a question in Slovak (paid, under a cent)")
    ask.add_argument("question")
    ask.add_argument("--engine", choices=["langchain", "hand"], default="langchain")
    ask.add_argument("--trace", action="store_true", help="record a LangChain run in LangSmith")
    evaluate = commands.add_parser(
        "eval", help="ask and score the test questions (paid, about $0.25)"
    )
    evaluate.add_argument("--search-only", action="store_true", help="score only the search (free)")
    evaluate.add_argument("--only", default="", help="only questions whose id starts with this")
    evaluate.add_argument(
        "--strong-judge", action="store_true", help="let Sonnet judge correctness (about $0.50)"
    )
    evaluate.add_argument("--langsmith", action="store_true", help="also show it in LangSmith")
    evaluate.add_argument("--note", default="", help="what is different in this run")
    args = parser.parse_args()
    if args.command == "ask" and args.trace and args.engine == "hand":
        parser.error("--trace works only with the langchain engine")

    match args.command:
        case "download":
            print(f"Saved in {download.download()}")
        case "build":
            _build()
        case "index" | "search" | "ask" | "eval":
            _rag(args)


if __name__ == "__main__":
    main()
