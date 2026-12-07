#!/usr/bin/env python3
"""
Collect open jobs at portfolio companies and write docs/jobs.json for the job board.

Sources:
  companies.csv   - every company on the board. ats = greenhouse, lever, ashby,
                    workable, breezy or workday pulls jobs from that feed;
                    ats = scrape reads the company's careers page (rules in scrapers.json);
                    ats = manual means its jobs are typed into manual_jobs.csv
                    (spreadsheet rows also act as a backup if a scrape fails)
  manual_jobs.csv - jobs entered by hand for companies with no feed

Run:  python scripts/build_jobs.py
Uses only the Python standard library.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPANIES_CSV = ROOT / "companies.csv"
MANUAL_CSV = ROOT / "manual_jobs.csv"
OUT_JSON = ROOT / "docs" / "jobs.json"

TIMEOUT = 30
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36 PortfolioJobBoard/1.0")
CARRY_OVER_DAYS = 3  # keep a company's last good jobs this long if its source fails


# --------------------------------------------------------------------------- #
# HTTP helper
# --------------------------------------------------------------------------- #
def get_json(url: str, data: dict | None = None, headers: dict | None = None, retries: int = 3):
    """GET (or POST when data is given) and parse JSON. Retries politely when a site
    says it's busy (HTTP 429) or has a temporary server error."""
    body = json.dumps(data).encode() if data is not None else None
    h = {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Language": "en-US,en;q=0.9"}
    if body:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=body, headers=h, method="POST" if body else "GET")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == retries:
                raise
            wait = exc.headers.get("Retry-After")
            time.sleep(min(int(wait), 120) if wait and wait.isdigit() else 10 * (attempt + 1) ** 2)


# --------------------------------------------------------------------------- #
# Feed adapters. Each parser returns a list of dicts with keys:
#   title, location, remote ("yes"/"hybrid"/"no"/""), team, url, posted (YYYY-MM-DD or "")
# --------------------------------------------------------------------------- #
def _date(value) -> str:
    """Normalize ISO strings or epoch-milliseconds to YYYY-MM-DD."""
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(value))
    return m.group(1) if m else ""


def parse_greenhouse(payload, company_name: str = "") -> list[dict]:
    jobs = []
    for j in payload.get("jobs", []):
        # Skip a top-level department that is just the company's own name.
        depts = [d.get("name", "") for d in j.get("departments") or []
                 if d.get("name") and d.get("name", "").lower() != company_name.lower()]
        loc = (j.get("location") or {}).get("name", "")
        jobs.append(dict(
            title=j.get("title", ""),
            location=loc,
            remote="yes" if "remote" in loc.lower() else "",
            team=depts[0] if depts else "",
            url=j.get("absolute_url", ""),
            posted=_date(j.get("first_published") or j.get("updated_at")),
        ))
    return jobs


def fetch_greenhouse(account: str, company: str = "", **_):
    return parse_greenhouse(get_json(
        f"https://boards-api.greenhouse.io/v1/boards/{account}/jobs?content=true"), company)


def parse_lever(payload, **_) -> list[dict]:
    jobs = []
    for j in payload:
        cats = j.get("categories") or {}
        wt = (j.get("workplaceType") or "").lower()
        all_locs = cats.get("allLocations") or []
        loc = ", ".join(all_locs) if len(all_locs) > 1 else (cats.get("location") or "".join(all_locs))
        jobs.append(dict(
            title=j.get("text", ""),
            location=loc,
            remote={"remote": "yes", "hybrid": "hybrid", "on-site": "no", "onsite": "no"}.get(
                wt, "yes" if "remote" in loc.lower() else ""),
            team=cats.get("team") or cats.get("department") or "",
            url=j.get("hostedUrl", ""),
            posted=_date(j.get("createdAt")),
        ))
    return jobs


def fetch_lever(account: str, **_):
    return parse_lever(get_json(f"https://api.lever.co/v0/postings/{account}?mode=json"))


def parse_ashby(payload, **_) -> list[dict]:
    jobs = []
    for j in payload.get("jobs", []):
        if j.get("isListed") is False:
            continue
        wt = (j.get("workplaceType") or "").lower()
        remote = "yes" if j.get("isRemote") or wt == "remote" else ("hybrid" if wt == "hybrid" else "")
        if not remote and wt in ("onsite", "on-site"):
            remote = "no"
        jobs.append(dict(
            title=j.get("title", ""),
            location=", ".join([j.get("location") or ""] + [
                s.get("location", "") for s in j.get("secondaryLocations") or [] if s.get("location")]).strip(", "),
            remote=remote,
            team=j.get("department") or j.get("team") or "",
            url=j.get("jobUrl") or j.get("applyUrl", ""),
            posted=_date(j.get("publishedAt")),
        ))
    return jobs


def fetch_ashby(account: str, **_):
    return parse_ashby(get_json(f"https://api.ashbyhq.com/posting-api/job-board/{account}"))


def parse_workable(payload, account: str = "", **_) -> list[dict]:
    jobs = []
    for j in payload.get("jobs", []):
        parts = [j.get("city"), j.get("state"), j.get("country")]
        loc = ", ".join(p for p in parts if p)
        url = j.get("url") or j.get("application_url") or (
            f"https://apply.workable.com/{account}/j/{j.get('shortcode')}/" if j.get("shortcode") else "")
        jobs.append(dict(
            title=j.get("title", ""),
            location=loc,
            remote="yes" if j.get("telecommuting") else "",
            team=j.get("department", "") or "",
            url=url,
            posted=_date(j.get("published_on") or j.get("created_at")),
        ))
    return jobs


def fetch_workable(account: str, **_):
    return parse_workable(get_json(
        f"https://apply.workable.com/api/v1/widget/accounts/{account}"), account)


def parse_breezy(payload, **_) -> list[dict]:
    jobs = []
    for j in payload:
        loc = j.get("location") or {}
        jobs.append(dict(
            title=j.get("name", ""),
            location=loc.get("name", "") if isinstance(loc, dict) else str(loc),
            remote="yes" if isinstance(loc, dict) and loc.get("is_remote") else "",
            team=j.get("department", "") or "",
            url=j.get("url", ""),
            posted=_date(j.get("published_date")),
        ))
    return jobs


def fetch_breezy(account: str, **_):
    return parse_breezy(get_json(f"https://{account}.breezy.hr/json"))


def parse_workday(payload, base_url: str) -> list[dict]:
    jobs = []
    for j in payload.get("jobPostings", []):
        loc = j.get("locationsText", "")
        title = j.get("title", "")
        jobs.append(dict(
            title=title,
            location=loc,
            remote="yes" if "remote" in f"{loc} {title}".lower() else "",
            team="",
            url=base_url + j.get("externalPath", ""),
            posted="",  # Workday only says "Posted 3 Days Ago"
        ))
    return jobs


def fetch_workday(account: str, workday_site: str = "", **_):
    # workday_site looks like "wd1/CityblockExternalCareerSite"
    pod, site = workday_site.split("/", 1)
    host = f"https://{account}.{pod}.myworkdayjobs.com"
    api = f"{host}/wday/cxs/{account}/{site}/jobs"
    site_url = f"{host}/{site}"
    try:
        return _workday_pages(api, site_url, lambda payload: get_json(
            api, payload, headers={"Origin": host, "Referer": site_url}))
    except urllib.error.HTTPError as exc:
        if exc.code not in (403, 429):
            raise
        # Workday sometimes refuses plain requests from cloud servers. Load the
        # careers site in a real browser and ask for the jobs from there instead.
        import scrapers
        return _workday_pages(api, site_url, scrapers.browser_json_fetcher(site_url, api))


def _workday_pages(api: str, site_url: str, post) -> list[dict]:
    out, offset, total = [], 0, None
    while True:
        page = post({"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""})
        if total is None:
            total = page.get("total", 0)  # Workday only reports the total on the first page
        batch = parse_workday(page, site_url)
        out.extend(batch)
        offset += 20
        if not batch or offset >= total or offset > 1000:
            break
    return out


def parse_esusu(payload, board_id: str) -> list[dict]:
    names = {"USA": "United States", "Esusu, Inc": "United States"}
    jobs = []
    for j in payload.get("data", []):
        locs = [names.get(l, l) for l in j.get("locations") or []]
        team = (j.get("teams") or j.get("departments") or [""])[0]
        jobs.append(dict(
            title=j.get("title", ""),
            location="; ".join(locs),
            remote="yes",  # Esusu is fully remote
            team=team,
            url=f"https://jobs.deel.com/{board_id}/job-details/{j.get('id')}/overview",
            posted=_date(j.get("created_at")),
        ))
    return jobs


def fetch_esusu(account: str, **_):
    return parse_esusu(get_json("https://resident-api.esusurent.com/v1/careers/jobs",
                                headers={"Origin": "https://www.esusurent.com",
                                         "Referer": "https://www.esusurent.com/careers"}), account)


ADAPTERS = {
    "esusu": fetch_esusu,
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "workable": fetch_workable,
    "breezy": fetch_breezy,
    "workday": fetch_workday,
}


# --------------------------------------------------------------------------- #
# Normalization
# --------------------------------------------------------------------------- #
FUNCTION_RULES = [
    ("Clinical", r"therapist|clinician|clinical|nurse|physician|medical director|dietitian|psychiatr|"
                 r"psycholog|bcba|behavior tech|patient|care coordinator|lcsw|\blpc\b|lmft|counselor"),
    ("Engineering", r"engineer|developer|devops|\bsre\b|software|backend|back end|frontend|full.?stack|"
                    r"infrastructure|cyber|\bqa\b|machine learning|\bml\b"),
    ("Data", r"\bdata\b|analytics|data scien"),
    ("Design", r"design|\bux\b|\bui\b|creative"),
    ("Product", r"product manager|product owner|\bproduct\b"),
    ("Sales", r"sales|account executive|business development|\bbdr\b|\bsdr\b|partnership|account manager|"
              r"revenue"),
    ("Marketing", r"marketing|growth|brand|content|social media|communications|\bpr\b|media producer|\babm\b"),
    ("Customer Success", r"customer|support|success|client|experience specialist"),
    ("Finance", r"financ|accountant|accounting|controller|\btax\b|fp&a|treasury|payroll|\bfx\b"),
    ("People", r"recruit|talent|people|\bhr\b|human resources"),
    ("Operations", r"operations|\bops\b|program manager|project manager|administrative|assistant|"
                   r"compliance|risk|legal|contract|strategy|chief of staff|navigator"),
]


def classify(title: str, team: str) -> str:
    """Pick a job function from the title first, then the team name."""
    for source in (title.lower(), team.lower()):
        for name, pattern in FUNCTION_RULES:
            if re.search(pattern, source):
                return name
    return "Other"


def norm_workplace(value: str, location: str) -> str:
    v = (value or "").strip().lower()
    if v in ("yes", "remote", "true", "y"):
        return "Remote"
    if v == "hybrid":
        return "Hybrid"
    if v in ("no", "on-site", "onsite", "false", "n"):
        return "On-site"
    return "Remote" if re.search(r"\bremot[eo]\b", (location or "").lower()) else ""


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def make_job(company: dict, raw: dict, source: str) -> dict | None:
    title = (raw.get("title") or "").strip()
    url = (raw.get("url") or "").strip()
    if not title or not url.startswith(("http://", "https://")):
        return None
    location = (raw.get("location") or "").strip()
    team = (raw.get("team") or "").strip()
    return {
        "company": company["company"],
        "website": company.get("website", ""),
        "sector": company.get("sector", ""),
        "title": title,
        "location": location,
        "workplace": norm_workplace(raw.get("remote", ""), location),
        "team": team,
        "function": classify(title, team),
        "url": url,
        "posted": raw.get("posted", ""),
        "source": source,
    }


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def build() -> tuple[list[dict], list[dict]]:
    jobs, status = [], []
    companies = [c for c in read_csv(COMPANIES_CSV) if c.get("include", "yes").lower() != "no"]
    company_info = {c["company"]: c for c in companies}

    # Companies read from their own career pages (rules in scrapers.json).
    # Companies whose live source worked; their spreadsheet rows are only a backup.
    scraped_ok: set[str] = set()
    to_scrape = [c for c in companies if c.get("ats", "").lower() == "scrape"]
    if to_scrape:
        import scrapers  # needs Playwright; imported only when used
        results = scrapers.scrape([c["company"] for c in to_scrape])
        for c in to_scrape:
            raw_jobs, err = results.get(c["company"], (None, "not run"))
            entry = {"company": c["company"], "source": "scrape", "jobs": 0, "ok": True, "error": ""}
            made = [j for j in (make_job(c, r, "scrape") for r in raw_jobs or []) if j]
            if made:
                jobs.extend(made)
                entry["jobs"] = len(made)
                scraped_ok.add(c["company"])
            else:
                # Zero jobs from a page that normally lists some usually means the page
                # changed. Flag it, and fall back to that company's spreadsheet rows.
                entry.update(ok=False, error=(err or "Found 0 jobs on the page") +
                             " (using spreadsheet rows instead, if any)")
            status.append(entry)
            flag = "OK " if entry["ok"] else "ERR"
            print(f"{flag} {c['company']:<32} {'scrape':<10} {entry['jobs']:>3} {entry['error']}")

    for c in companies:
        ats = c.get("ats", "").lower()
        if ats in ("manual", "scrape"):  # handled above / from manual_jobs.csv
            continue
        adapter = ADAPTERS.get(ats)
        entry = {"company": c["company"], "source": ats, "jobs": 0, "ok": True, "error": ""}
        if not adapter:
            entry.update(ok=False, error=f"Unknown hiring system '{ats}'")
        else:
            try:
                raw_jobs = adapter(c["account"], company=c["company"], workday_site=c.get("workday_site", ""))
                made = [j for j in (make_job(c, r, ats) for r in raw_jobs) if j]
                jobs.extend(made)
                entry["jobs"] = len(made)
                scraped_ok.add(c["company"])  # spreadsheet rows for it are backup only
            except Exception as exc:  # one broken feed must not break the whole board
                entry.update(ok=False, error=f"{type(exc).__name__}: {exc}"[:300])
        status.append(entry)
        flag = "OK " if entry["ok"] else "ERR"
        print(f"{flag} {c['company']:<32} {ats:<10} {entry['jobs']:>3} {entry['error']}")

    # Safety net: if a company's source failed today but worked recently, keep its
    # jobs from the last good refresh instead of dropping them from the board.
    today = datetime.now(timezone.utc).date()
    prev = {}
    if OUT_JSON.exists():
        try:
            prev = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        except ValueError:
            prev = {}
    prev_success = {e["company"]: e.get("last_success", "") for e in prev.get("status", [])
                    if e.get("source") != "manual"}
    for entry in status:
        if entry["ok"]:
            entry["last_success"] = today.isoformat()
            continue
        last = prev_success.get(entry["company"], "")
        entry["last_success"] = last
        if not last or today - datetime.fromisoformat(last).date() > timedelta(days=CARRY_OVER_DAYS):
            continue
        old_jobs = [j for j in prev.get("jobs", [])
                    if j["company"] == entry["company"] and j.get("source") != "manual"]
        if old_jobs:
            jobs.extend(old_jobs)
            entry["carried_over"] = True
            entry["jobs"] = len(old_jobs)
            scraped_ok.add(entry["company"])  # don't also show its spreadsheet rows
            print(f"    {entry['company']}: kept {len(old_jobs)} jobs from {last} while its source is down")

    manual_counts: dict[str, int] = {}
    for row in read_csv(MANUAL_CSV):
        if row.get("show", "yes").lower() == "no" or not row.get("company"):
            continue
        if row["company"] in scraped_ok:  # live page read successfully; spreadsheet rows are backup only
            continue
        info = company_info.get(row["company"], {"company": row["company"]})
        job = make_job(info, {
            "title": row.get("title"), "location": row.get("location"), "remote": row.get("remote"),
            "team": row.get("team"), "url": row.get("apply_url"), "posted": row.get("date_added"),
        }, "manual")
        if job:
            jobs.append(job)
            manual_counts[job["company"]] = manual_counts.get(job["company"], 0) + 1
    for name, n in sorted(manual_counts.items()):
        status.append({"company": name, "source": "manual", "jobs": n, "ok": True, "error": ""})
    print(f"Spreadsheet: {sum(manual_counts.values())} jobs from {len(manual_counts)} companies")

    # De-duplicate identical postings (same company, title and link).
    seen, unique = set(), []
    for j in jobs:
        key = (j["company"].lower(), j["title"].lower(), j["url"])
        if key not in seen:
            seen.add(key)
            unique.append(j)
    unique.sort(key=lambda j: (j["company"].lower(), j["title"].lower()))
    return unique, status


def main() -> int:
    jobs, status = build()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "job_count": len(jobs),
        "company_count": len({j["company"] for j in jobs}),
        "jobs": jobs,
        "status": status,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    failures = [s for s in status if not s["ok"] and not s.get("carried_over")]
    covered = [s for s in status if s.get("carried_over")]
    print(f"\nWrote {len(jobs)} jobs from {payload['company_count']} companies to {OUT_JSON.relative_to(ROOT)}")
    if covered:
        print(f"\n{len(covered)} source(s) failed today but their recent jobs are still shown:")
        for s in covered:
            print(f"  - {s['company']} (last worked {s['last_success']}): {s['error']}")
    if failures:
        print(f"\n{len(failures)} source(s) failed:")
        for s in failures:
            print(f"  - {s['company']}: {s['error']}")
        # Non-zero exit makes GitHub email the repo owner. The workflow publishes
        # the board with every other company's jobs before this check fails.
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
