"""Command line. Run `uv run study-advisor --help` for the list of commands."""

import argparse
import contextlib
import subprocess
import sys
from types import ModuleType

from study_advisor import config
from study_advisor.ingest import download, pipeline
from study_advisor.rag.prompt import Answer


def _build() -> None:
    problems = pipeline.run(download.latest_snapshot())
    print(f"Database: {config.DB_PATH}\nReport:   {config.REPORT_PATH}")
    if problems:
        print("\nProblems to look at:", *problems, sep="\n- ")
        sys.exit(1)
    print("No problems found.")


def _tag(check: bool) -> None:
    from study_advisor.enrich import tags

    if check:
        for scorer in ("jev", "claude"):
            result, cost = tags.check(scorer)
            print(
                f"{scorer:<7} important topics (F1) {result['f1']:.2f}   same score "
                f"{result['same']:.0%}   off by 2 or more {result['far']}   ${cost:.4f}"
            )
        return
    count, cost = tags.update()
    print(f"{count} texts scored. Cost: ${cost:.4f}\nNow run: uv run study-advisor build")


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


ENGINES = ["agent", "langchain", "hand"]


def _engine(name: str) -> ModuleType:
    """The agent is the real advisor. The other two are basic RAG, kept for learning."""
    if name == "agent":
        from study_advisor.agent import advisor as engine
    elif name == "langchain":
        from study_advisor.rag import with_langchain as engine
    else:
        from study_advisor.rag import by_hand as engine
    return engine


def _trace() -> None:
    from study_advisor.settings import enable_tracing

    if not enable_tracing():
        print("LANGSMITH_API_KEY is not set, so this run is not traced.", file=sys.stderr)


def _print_answer(result: Answer, steps: bool) -> None:
    if steps:
        print(*(f"-> {call}" for call in result.tools), sep="\n")
    print(result.text)
    cited = [
        f"[{number}] {source.title}  {source.url}"
        for number, source in enumerate(result.sources, start=1)
        if f"[{number}]" in result.text
    ]
    if cited:
        print("\nZdroje:", *cited, sep="\n")
    print(f"\n{result.input_tokens} + {result.output_tokens} tokens, ${result.cost:.5f}")


def _ask(args: argparse.Namespace) -> None:
    if args.trace:
        _trace()
    _print_answer(_engine(args.engine).answer(args.question), args.steps)


def _chat(args: argparse.Namespace) -> None:
    from study_advisor.agent import advisor

    if args.trace:
        _trace()
    thread = advisor.new_thread()
    print("Pýtaj sa na štúdium na FHI. Prázdny riadok rozhovor ukončí.")
    while question := input("\nTy: ").strip():
        print()
        _print_answer(advisor.reply(question, thread), args.steps)


def _eval(args: argparse.Namespace) -> None:
    from study_advisor.evaluation import run
    from study_advisor.evaluation.questions import load
    from study_advisor.rag import by_hand, prompt

    questions = load(args.only)
    if args.engine != "agent" or args.search_only:
        questions = [q for q in questions if not q.before]  # basic RAG has no memory
    if not questions:
        sys.exit(f"No question id starts with any of {args.only}")
    if args.search_only:
        rows = run.run_search(questions, by_hand.retrieve)
        for row in rows:
            if row["found"] is not None and row["found"] < 1:
                print(f"{row['id']}: found {row['found']:.0%}")
        print(run.search_summary(rows))
        return

    engine = _engine(args.engine)
    if args.engine == "agent":
        ask = lambda q: engine.answer(q.question, q.before)  # noqa: E731
        instructions = engine.system_prompt()
    else:
        ask = lambda q: engine.answer(q.question)  # noqa: E731
        instructions = prompt.SYSTEM
    about = {"engine": args.engine, "effort": prompt.EFFORT, "system_prompt": instructions}
    result = run.run(questions, ask, args.note, about)
    print(run.summary(result))
    if args.only != [""]:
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


def _web() -> None:
    page = str(config.ROOT / "streamlit_app.py")
    # The address means that only this computer can open the page.
    command = [sys.executable, "-m", "streamlit", "run", page, "--server.address", "localhost"]
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C is how the page is stopped
        subprocess.run(command, cwd=config.ROOT, check=False)  # settings are in .streamlit/


def _publish() -> None:
    from study_advisor import online

    print(
        f"Published the database and {online.publish()} vectors. Reboot the online app to use them."
    )


def _rag(args: argparse.Namespace) -> None:
    from qdrant_client.http.exceptions import ResponseHandlingException

    try:
        match args.command:
            case "index":
                _index()
            case "publish":
                _publish()
            case "search":
                _search(args.question)
            case "ask":
                _ask(args)
            case "chat":
                _chat(args)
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
    tag = commands.add_parser("tag", help="score topics of new or changed subjects (paid, cents)")
    tag.add_argument(
        "--check", action="store_true", help="only compare the models with a person's scores"
    )
    commands.add_parser("index", help="embed new or changed documents into Qdrant (paid, cents)")
    search = commands.add_parser("search", help="show what a question finds, without an answer")
    search.add_argument("question")
    ask = commands.add_parser("ask", help="answer a question in Slovak (paid, under a cent)")
    ask.add_argument("question")
    ask.add_argument("--engine", choices=ENGINES, default="agent")
    chat = commands.add_parser("chat", help="talk to the advisor, which remembers the conversation")
    for command in (ask, chat):
        command.add_argument("--steps", action="store_true", help="show which tools were called")
        command.add_argument("--trace", action="store_true", help="record the run in LangSmith")
    commands.add_parser("web", help="open the web page on this computer")
    commands.add_parser("publish", help="send the data to GitHub for the online version")
    evaluate = commands.add_parser(
        "eval", help="ask and score the test questions (paid, about $0.25)"
    )
    evaluate.add_argument("--search-only", action="store_true", help="score only the search (free)")
    evaluate.add_argument("--engine", choices=ENGINES, default="agent")
    evaluate.add_argument(
        "--only", nargs="+", default=[""], help="only questions whose id starts with one of these"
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
        case "web":
            _web()
        case "tag":
            _tag(args.check)
        case "index" | "search" | "ask" | "chat" | "eval" | "publish":
            _rag(args)


if __name__ == "__main__":
    main()
