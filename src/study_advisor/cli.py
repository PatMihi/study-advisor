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
    args = parser.parse_args()
    if args.command == "ask" and args.trace and args.engine == "hand":
        parser.error("--trace works only with the langchain engine")

    match args.command:
        case "download":
            print(f"Saved in {download.download()}")
        case "build":
            _build()
        case "index" | "search" | "ask":
            _rag(args)


if __name__ == "__main__":
    main()
