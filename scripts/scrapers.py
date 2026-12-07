"""
Read jobs from career pages that have no hiring-system feed.

Each company's rule lives in scrapers.json. A real (headless) browser opens the page,
so jobs that only appear after the page loads are still found. The same extraction
code (scripts/extract.js) runs on every page; only the CSS selectors differ.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_FILE = ROOT / "scrapers.json"
EXTRACT_JS = (Path(__file__).parent / "extract.js").read_text(encoding="utf-8")
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36 PortfolioJobBoard/1.0")


def load_rules() -> dict:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def extract_from_page(page, rule: dict) -> list[dict]:
    """Run the extraction code on an already-loaded page."""
    if rule.get("wait_for"):
        try:
            page.wait_for_selector(rule["wait_for"], timeout=15000)
        except Exception:
            pass  # fall through; zero results is reported by the caller
    jobs = page.evaluate(EXTRACT_JS, rule)
    for j in jobs:
        if not j.get("location") and rule.get("default_location"):
            j["location"] = rule["default_location"]
        j["remote"] = rule.get("default_remote", "")
        j["posted"] = ""
    return jobs


def scrape(companies: list[str], _route=None) -> dict[str, tuple[list[dict] | None, str]]:
    """Return {company: (jobs or None, error message)} for the given companies.

    _route is for tests only: a Playwright route handler that serves saved pages."""
    rules = load_rules()
    results: dict[str, tuple[list[dict] | None, str]] = {}
    missing = [c for c in companies if c not in rules]
    for c in missing:
        results[c] = (None, "No scraping rule in scrapers.json")
    todo = [c for c in companies if c in rules]
    if not todo:
        return results

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        for c in todo:
            results[c] = (None, "Playwright is not installed, so pages can't be read")
        return results

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(user_agent=USER_AGENT, locale="en-US")
        if _route:
            context.route("**/*", _route)
        for company in todo:
            rule = rules[company]
            page = context.new_page()
            try:
                page.goto(rule["url"], wait_until="networkidle", timeout=45000)
                page.wait_for_timeout(int(rule.get("settle_ms", 1500)))
                jobs = extract_from_page(page, rule)
                note = ""
                if not jobs:  # say what the page showed, e.g. a security check
                    title = page.title()[:80]
                    text = " ".join(page.inner_text("body").split())[:120]
                    note = f'Found 0 jobs. Page title: "{title}". Page starts: "{text}"'
                results[company] = (jobs, note)
            except Exception as exc:
                results[company] = (None, f"{type(exc).__name__}: {exc}"[:300])
            finally:
                page.close()
        browser.close()
    return results


def browser_json_fetcher(site_url: str, api_url: str):
    """Return post(payload) -> JSON that sends the request from inside a real browser
    tab on site_url. Used when a site refuses plain requests from cloud servers."""
    import atexit
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    page = browser.new_context(user_agent=USER_AGENT, locale="en-US").new_page()
    page.goto(site_url, wait_until="networkidle", timeout=60000)

    def close():
        try:
            browser.close()
            pw.stop()
        except Exception:
            pass
    atexit.register(close)

    def post(payload: dict):
        result = page.evaluate(
            """async ([url, body]) => {
                 const r = await fetch(url, {method: 'POST', body: JSON.stringify(body),
                   headers: {'Content-Type': 'application/json', 'Accept': 'application/json'}});
                 return {status: r.status, text: await r.text()};
               }""",
            [api_url, payload],
        )
        if result["status"] != 200:
            raise RuntimeError(f"Browser request refused (HTTP {result['status']})")
        return json.loads(result["text"])

    return post
