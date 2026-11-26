"""
Pure data logic for the job scraper – no browser here, so everything is easy to test.

  normalize()   raw card data from the page  -> clean Job record
  seniority()   job title                    -> "intern" / "junior" / "mid" / "senior" / ...
  matches()     does a job match the keywords the user cares about?
  save_jobs()   store jobs in SQLite and report which ones are new since the last run
"""
import csv
import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


@dataclass
class Job:
    url: str           # unique key – the same job always has the same link
    title: str
    company: str
    workplace: str     # Office / Hybrid / Remote
    commitment: str    # Full Time / Part Time
    level: str         # intern / junior / mid / senior / lead / unknown


# Order matters: the first rule that matches wins ("Junior-Mid" -> junior).
_LEVEL_RULES = [
    ("intern", r"\b(intern|internship|trainee|rookie)\b"),
    ("junior", r"\bjunior\b|\bjr\b"),
    ("lead", r"\b(lead|head|principal|staff|director|chief)\b"),
    ("senior", r"\bsenior\b|\bsr\b"),
    ("mid", r"\bmid\b"),
]


def seniority(title: str) -> str:
    t = title.lower()
    for level, pattern in _LEVEL_RULES:
        if re.search(pattern, t):
            return level
    return "unknown"


def company_from(url: str, logo_alt: str = "") -> str:
    """Prefer the logo's alt text; fall back to the career site's domain."""
    if logo_alt.strip():
        return logo_alt.strip()
    host = urlparse(url).hostname or ""
    parts = [p for p in host.split(".") if p not in ("www", "jobs", "careers", "career")]
    return parts[0].capitalize() if parts else "Unknown"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def normalize(raw: dict) -> Job:
    title = _clean(raw.get("title", ""))
    url = raw.get("url", "").strip()
    return Job(
        url=url,
        title=title,
        company=company_from(url, raw.get("company", "")),
        workplace=_clean(raw.get("workplace", "")) or "Unknown",
        commitment=_clean(raw.get("commitment", "")) or "Unknown",
        level=seniority(title),
    )


def matches(job: Job, keywords: list[str]) -> bool:
    """True if any keyword appears in the title as a whole word (AI != "maintain")."""
    if not keywords:
        return True
    title = job.title.lower()
    return any(re.search(rf"\b{re.escape(k.strip().lower())}\b", title) for k in keywords if k.strip())


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    url        TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    company    TEXT NOT NULL,
    workplace  TEXT,
    commitment TEXT,
    level      TEXT,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL
)
"""


def save_jobs(db_path: Path, jobs: list[Job]) -> list[Job]:
    """Insert or update jobs. Returns the jobs that were not in the database before."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(db_path) as db:
        db.execute(SCHEMA)
        known = {row[0] for row in db.execute("SELECT url FROM jobs")}
        new_jobs = [j for j in jobs if j.url not in known]
        db.executemany(
            """INSERT INTO jobs (url, title, company, workplace, commitment, level, first_seen, last_seen)
               VALUES (:url, :title, :company, :workplace, :commitment, :level, :now, :now)
               ON CONFLICT(url) DO UPDATE SET
                   title=excluded.title, company=excluded.company, workplace=excluded.workplace,
                   commitment=excluded.commitment, level=excluded.level, last_seen=excluded.last_seen""",
            [{**asdict(j), "now": now} for j in jobs],
        )
    return new_jobs


def export_csv(path: Path, jobs: list[Job]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig opens cleanly in Excel
        writer = csv.DictWriter(f, fieldnames=list(Job.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(j) for j in jobs)


def dedupe(jobs: list[Job]) -> list[Job]:
    """The same posting can appear twice (e.g. two cities); keep the first one per URL."""
    seen, unique = set(), []
    for j in jobs:
        if j.url and j.url not in seen:
            seen.add(j.url)
            unique.append(j)
    return unique
