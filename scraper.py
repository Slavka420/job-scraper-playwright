"""
Job scraper built with Playwright.

Opens a careers page in a real browser, clicks "Load more" until every job is visible,
extracts each job card, stores the results in SQLite and shows what is new since the last run.

Usage:
    python scraper.py                              # all jobs
    python scraper.py --keywords junior,intern,ai  # only titles with these words
    python scraper.py --headed                     # watch the browser do the work
"""
import argparse
import sys
import time
from collections import Counter
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from jobs import dedupe, export_csv, matches, normalize, save_jobs

HERE = Path(__file__).parent
DEFAULT_URL = "https://tesonet.com/careers/"

# One place to change if the site's HTML changes.
SELECTORS = {
    "card": ".job-item",
    "load_more": "text=Load more",
}

# Runs inside the page: turns every job card into a plain dict.
EXTRACT_JS = r"""(cards) => cards.map(card => {
    const link = card.querySelector('a');
    const text = sel => (card.querySelector(sel)?.innerText || '').trim();
    return {
        url: link ? link.href : '',
        title: text('.job-title'),
        company: card.querySelector('img.job-company-logo')?.alt || '',
        workplace: text('.workplace-type'),
        commitment: text('.commitment'),
    };
})"""


def load_all_jobs(page, max_clicks: int, delay_s: float) -> int:
    """Click "Load more" until it disappears. Returns how many times it was clicked."""
    clicks = 0
    while clicks < max_clicks:
        button = page.locator(SELECTORS["load_more"]).first
        if button.count() == 0 or not button.is_visible():
            break
        before = page.locator(SELECTORS["card"]).count()
        button.click()
        clicks += 1
        try:  # wait until new cards actually appear instead of sleeping blindly
            page.wait_for_function(
                "([sel, n]) => document.querySelectorAll(sel).length > n",
                arg=[SELECTORS["card"], before], timeout=10_000,
            )
        except PlaywrightTimeout:
            break
        time.sleep(delay_s)  # be polite to the server
    return clicks


def scrape(url: str, browser_channel: str, headed: bool, max_clicks: int, delay_s: float) -> list[dict]:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel or None, headless=not headed)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        # "attached" = present in the HTML; the card wrapper itself has no visible box on this site
        page.wait_for_selector(SELECTORS["card"], state="attached", timeout=15_000)
        clicks = load_all_jobs(page, max_clicks, delay_s)
        raw = page.eval_on_selector_all(SELECTORS["card"], EXTRACT_JS)
        browser.close()
    print(f"Clicked 'Load more' {clicks} times, found {len(raw)} job cards.")
    return raw


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape job postings with Playwright.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--keywords", default="", help="comma-separated, e.g. junior,intern,ai")
    parser.add_argument("--browser", default="msedge",
                        help="installed browser channel: msedge, chrome, or '' for Playwright's Chromium")
    parser.add_argument("--headed", action="store_true", help="show the browser window")
    parser.add_argument("--max-clicks", type=int, default=50)
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between 'Load more' clicks")
    parser.add_argument("--db", default=str(HERE / "jobs.db"))
    parser.add_argument("--csv", default=str(HERE / "jobs.csv"))
    args = parser.parse_args()

    raw = scrape(args.url, args.browser, args.headed, args.max_clicks, args.delay)
    jobs = dedupe([normalize(r) for r in raw])
    if not jobs:
        print("No jobs found – the page layout may have changed (check SELECTORS).")
        return 1

    new_jobs = save_jobs(Path(args.db), jobs)
    keywords = [k for k in args.keywords.split(",") if k.strip()]
    selected = [j for j in jobs if matches(j, keywords)]
    export_csv(Path(args.csv), selected)

    print(f"\nUnique jobs: {len(jobs)} | new since last run: {len(new_jobs)} | "
          f"matching {keywords or 'all'}: {len(selected)}")
    print("By company:", ", ".join(f"{c} {n}" for c, n in Counter(j.company for j in jobs).most_common(8)))
    print("By level:  ", ", ".join(f"{l} {n}" for l, n in Counter(j.level for j in jobs).most_common()))

    to_show = [j for j in selected if j in new_jobs] if len(new_jobs) < len(jobs) else selected
    if to_show:
        print("\n" + ("New matching jobs:" if len(new_jobs) < len(jobs) else "Matching jobs:"))
        for j in to_show[:30]:
            print(f"  [{j.level:7}] {j.title} – {j.company} ({j.workplace}) {j.url}")
    else:
        print("\nNo new matching jobs since the last run.")
    print(f"\nSaved: {args.db}  and  {args.csv}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
