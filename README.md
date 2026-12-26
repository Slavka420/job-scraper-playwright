# Job scraper with Playwright

A Python + Playwright scraper that collects every job posting from a careers page, stores them in SQLite and tells you **what is new since the last run**. I built it to follow open positions across a group of tech companies during my own job search.

It grew into a larger project: [Lithuanian IT job ads in SQL](https://github.com/Slavka420/lithuanian-it-job-market).

```
$ python scraper.py --keywords junior,intern,ai
Clicked 'Load more' 1 times, found 232 job cards.

Unique jobs: 232 | new since last run: 0 | matching ['junior', 'intern', 'ai']: 22
By company: Nord Security 97, Source 76, Surfshark 35, CyberCare 9, nexos.ai 8, Mediatech 4, Tesonet 3
By level:   senior 114, unknown 63, lead 34, mid 13, junior 8
```

The run above is from 26 November 2026. It took about 15 seconds.

## What it does

1. Opens the page in a real browser (Playwright, headless by default).
2. Clicks **"Load more"** until all postings are loaded. It waits for new cards to appear instead of sleeping blindly, and pauses between clicks to be polite to the server.
3. Extracts each card: title, company, workplace (Office / Hybrid / Remote), employment type and link.
4. Cleans the data, detects the **seniority level** from the title (intern / junior / mid / senior / lead) and removes duplicates.
5. Saves everything to **SQLite** (`first_seen` / `last_seen` per job) and reports which postings are new.
6. Exports the jobs that match your keywords to **CSV** (opens directly in Excel).

## Design

| File | Responsibility |
|---|---|
| `scraper.py` | Browser work only: navigation, pagination, extraction (Playwright) |
| `jobs.py` | Pure Python logic: normalising, seniority detection, keyword matching, SQLite, CSV |
| `tests/test_jobs.py` | Unit tests for the logic – they run offline, without a browser |

- **Selectors in one place** (`SELECTORS`) – if the site's HTML changes, only one line needs updating.
- **Whole-word keyword matching** – `ai` matches "AI Agent Analyst" but not "Maintenance".
- **Upsert into SQLite** – the URL is the primary key, so re-running never creates duplicates.
- **Respects the site** – the target's `robots.txt` allows crawling; the scraper makes one page load per run plus a few "Load more" clicks.

## Run it

```bash
pip install -r requirements.txt
python scraper.py                                # all jobs
python scraper.py --keywords junior,intern,ai    # filter by title
python scraper.py --headed                       # watch the browser
python -m pytest                                 # run the tests
```

By default it uses the Microsoft Edge already installed on Windows (`--browser msedge`). To use Playwright's own Chromium instead: `playwright install chromium` and `--browser ""`.

## Tests

```
$ python -m pytest -q
7 passed
```

## What I learned

- Modern career pages load content with JavaScript, so a plain HTTP request is not enough – a real browser (Playwright) is needed.
- Waiting for a specific condition ("more cards than before") is faster and more reliable than fixed sleeps.
- `wait_for_selector` waits for a *visible* element by default; wrapper elements without their own box need `state="attached"`.
- Keeping the browser code and the data logic separate makes the logic easy to test.

## Next steps

- Run it on a schedule and send new matching jobs to email
- Add more career sites through small per-site adapters
- Store the data in PostgreSQL instead of SQLite

---
Author: Saulius Petkevičius – Artificial Intelligence Systems student at VILNIUS TECH
