"""Paths, addresses and scope. Change the project's scope here, not in the code."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
DB_PATH = DATA / "advisor.sqlite"
VECTORS = DATA / "vectors"  # a copy of Qdrant in files, only on the server
REPORT_PATH = DATA / "data-report.md"
PLAN_DECISIONS = ROOT / "curated" / "study_plans.toml"
FACULTY_INFO = ROOT / "curated" / "faculty_info.toml"
TOPIC_SCORES = ROOT / "curated" / "subject_topics.json"  # written by a model
PERSON_SCORES = ROOT / "evals" / "topic_scores.csv"  # 30 subjects scored by hand

FACULTY = "FHI"
ACADEMIC_YEAR = "2025-2026"

CATALOGUE_URL = "https://programy.euba.sk"
PLANS_URL = "https://fhi.euba.sk/www_write/files"

# Listed by hand: the faculty's web pages do not allow scripts, but the PDFs download normally.
STUDY_PLAN_FILES = {
    "bDSE_22": "dse_studijny_plan.pdf",
    "bDAK_25": "dak_studijny_plan_rev.pdf",
    "bHI_22": "hi_studijny_plan_2026.pdf",
    "bUC_22": "uct_studijny_plan.pdf",
    "iAKT_22": "akt_studijny_plan.pdf",
    "iDSE_22": "dse_2st_studijny_plan.pdf",
    "iIM_22": "inf_man_studijny_plan.pdf",
    "iUA_22": "audit_studijny_plan.pdf",
}
