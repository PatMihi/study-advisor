"""Read text from PDFs. Reading is slow, so the text is saved next to the PDF and reused."""

import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from pypdf import PdfReader


def _extract(pdf: Path) -> str:
    cached = pdf.with_suffix(".txt")
    if cached.exists() and cached.stat().st_mtime >= pdf.stat().st_mtime:
        return cached.read_text(encoding="utf-8")
    pages = (page.extract_text() or "" for page in PdfReader(pdf).pages)
    lines = (re.sub(r"\s+", " ", line).strip() for line in "\n".join(pages).split("\n"))
    text = "\n".join(line for line in lines if line)
    cached.write_text(text, encoding="utf-8")
    return text


def read_folder(folder: Path) -> dict[str, str]:
    """Return {programme code: text} for every PDF in a folder."""
    pdfs = sorted(folder.glob("*.pdf"))
    with ProcessPoolExecutor(max_workers=4) as pool:
        return {pdf.stem: text for pdf, text in zip(pdfs, pool.map(_extract, pdfs), strict=True)}
