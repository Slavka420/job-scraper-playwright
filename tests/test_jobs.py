import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs import Job, company_from, dedupe, export_csv, matches, normalize, save_jobs, seniority  # noqa: E402


def make_job(title="AI Agent Analyst", url="https://example.com/1"):
    return Job(url=url, title=title, company="CyberCare", workplace="Office", commitment="Full Time",
               level=seniority(title))


def test_seniority_levels():
    assert seniority("Junior Web Scraping Engineer") == "junior"
    assert seniority("Account Manager | Junior-Mid") == "junior"
    assert seniority("Backend Engineer | Senior | Saily") == "senior"
    assert seniority("Principal AI Engineer") == "lead"
    assert seniority("Internship at AI Academy") == "intern"
    assert seniority("Data Analyst | Mid-Senior") == "senior"
    assert seniority("AI Agent Analyst") == "unknown"


def test_company_prefers_logo_alt_then_domain():
    assert company_from("https://nordsecurity.com/careers/x", "Nord Security") == "Nord Security"
    assert company_from("https://jobs.ashbyhq.com/cybercare/x") == "Ashbyhq"
    assert company_from("https://www.surfshark.com/career/x") == "Surfshark"


def test_normalize_cleans_whitespace_and_fills_defaults():
    job = normalize({"url": " https://a.com/1 ", "title": "  Junior\n  Engineer ", "company": "", "workplace": ""})
    assert job.title == "Junior Engineer"
    assert job.url == "https://a.com/1"
    assert job.level == "junior"
    assert job.workplace == "Unknown"


def test_matches_whole_words_only():
    job = make_job("AI Agent Analyst")
    assert matches(job, ["ai"])
    assert not matches(make_job("Maintenance Specialist"), ["ai"])   # "ai" inside a word is ignored
    assert matches(job, [])                                          # no filter -> everything matches
    assert matches(make_job("Junior Web Scraping Engineer"), ["intern", "junior"])


def test_dedupe_keeps_first_per_url():
    a, b = make_job(url="u1"), make_job(title="Other", url="u1")
    assert dedupe([a, b, make_job(url="")]) == [a]


def test_save_jobs_reports_only_new(tmp_path):
    db = tmp_path / "jobs.db"
    first = [make_job(url="u1"), make_job(url="u2")]
    assert len(save_jobs(db, first)) == 2
    assert [j.url for j in save_jobs(db, first + [make_job(url="u3")])] == ["u3"]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 3


def test_export_csv_has_header_and_rows(tmp_path):
    path = tmp_path / "jobs.csv"
    export_csv(path, [make_job()])
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].startswith("url,title,company")
    assert "AI Agent Analyst" in lines[1]
