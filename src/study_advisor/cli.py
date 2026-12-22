"""Command line: `study-advisor download` and `study-advisor build`."""

import argparse
import sys

from study_advisor import config
from study_advisor.ingest import download, pipeline


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles may not default to UTF-8
    parser = argparse.ArgumentParser(prog="study-advisor")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="download today's copy of the public data")
    commands.add_parser("build", help="build the database and data report from the latest copy")
    command = parser.parse_args().command

    if command == "download":
        print(f"Saved in {download.download()}")
        return
    problems = pipeline.run(download.latest_snapshot())
    print(f"Database: {config.DB_PATH}\nReport:   {config.REPORT_PATH}")
    if problems:
        print("\nProblems to look at:", *problems, sep="\n- ")
        sys.exit(1)
    print("No problems found.")


if __name__ == "__main__":
    main()
