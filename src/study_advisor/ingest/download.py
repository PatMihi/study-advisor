"""Download the public source files into a dated folder, politely and only once.

Files already in the folder are skipped, so an interrupted run can simply be repeated.
"""

import json
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from study_advisor import config

PAUSE_SECONDS = 1.0
USER_AGENT = "study-advisor (non-commercial learning project)"


@dataclass(frozen=True)
class Source:
    path: str  # where it is stored inside the snapshot folder
    url: str
    kind: str  # "json" or "pdf"


def catalogue_sources() -> list[Source]:
    return [
        Source(f"{name}.json", f"{config.CATALOGUE_URL}/data/sk/{name}.json", "json")
        for name in ("programmes", "subjects")
    ]


def pdf_sources(programme_codes: list[str]) -> list[Source]:
    base, faculty, year = config.CATALOGUE_URL, config.FACULTY, config.ACADEMIC_YEAR
    sources = []
    for code in programme_codes:
        sheet = f"{base}/downloads/informacne-listy/{year}/{faculty}/SK/{code}.pdf"
        profile = f"{base}/data/opisy/{faculty}/{code}_opis_SK.pdf"
        sources.append(Source(f"sheets/{code}.pdf", sheet, "pdf"))
        sources.append(Source(f"profiles/{code}.pdf", profile, "pdf"))
        if plan := config.STUDY_PLAN_FILES.get(code):
            sources.append(Source(f"plans/{code}.pdf", f"{config.PLANS_URL}/{plan}", "pdf"))
    return sources


def looks_valid(content: bytes, kind: str) -> bool:
    """The site answers 200 with an HTML page for missing files, so the status is not enough."""
    if kind == "pdf":
        return content.startswith(b"%PDF")
    return content.removeprefix(b"\xef\xbb\xbf").lstrip()[:1] in (b"[", b"{")


def fetch(client: httpx.Client, source: Source, folder: Path) -> str:
    target = folder / source.path
    if target.exists():
        return "kept"
    response = client.get(source.url)
    time.sleep(PAUSE_SECONDS)
    response.raise_for_status()
    if not looks_valid(response.content, source.kind):
        return "missing"
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    partial.write_bytes(response.content)
    partial.replace(target)
    return "downloaded"


def download(snapshot: str | None = None) -> Path:
    folder = config.RAW / (snapshot or date.today().isoformat())
    folder.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict[str, str]] = {}

    with httpx.Client(
        headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=True
    ) as client:

        def run(sources: list[Source]) -> None:
            for source in sources:
                status = fetch(client, source, folder)
                results[source.path] = {"url": source.url, "status": status}
                print(f"{status:<11} {source.path}")

        run(catalogue_sources())
        programmes = json.loads((folder / "programmes.json").read_text(encoding="utf-8-sig"))
        run(pdf_sources([p["code"] for p in programmes if p["facultyCode"] == config.FACULTY]))

    manifest = json.dumps(results, indent=2, ensure_ascii=False)
    (folder / "manifest.json").write_text(manifest, encoding="utf-8")
    return folder


def latest_snapshot() -> Path:
    folders = sorted(p for p in config.RAW.glob("*") if (p / "manifest.json").exists())
    if not folders:
        raise FileNotFoundError("No downloaded data. Run: uv run study-advisor download")
    return folders[-1]
