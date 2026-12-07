"""Scraper tests: run the real scraping rules against saved copies of each careers page.

Needs Playwright with Chromium (installed by the GitHub workflow). Skipped if missing.
Run:  python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import scrapers  # noqa: E402
import build_jobs as bj  # noqa: E402

PAGES = Path(__file__).parent / "pages"
SAVED = {
    "https://www.ycombinator.com/companies/measured/jobs": "yc_measured.html",
    "https://www.ycombinator.com/companies/emerge-career/jobs": "yc_emerge.html",
    "https://www.ellis.ai/careers": "ellis.html",
    "https://lumu.io/careers/": "lumu.html",
    "https://www.getontop.com/open-roles": "ontop.html",
    "https://www.heru.app/careers/": "heru.html",
    "https://www.afriex.com/careers": "afriex.html",
    "https://zoefinancial.com/careers": "zoe.html",
    "https://www.esusurent.com/careers": "esusu.html",
}


def serve_saved(route):
    name = SAVED.get(route.request.url)
    if name:
        route.fulfill(status=200, content_type="text/html; charset=utf-8",
                      body=(PAGES / name).read_text(encoding="utf-8"))
    else:
        route.abort()  # never touch the real internet in tests


def have_browser():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


@unittest.skipUnless(have_browser(), "Playwright/Chromium not installed")
class ScraperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = scrapers.scrape(list(SAVED_COMPANIES), _route=serve_saved)

    def jobs(self, company):
        jobs, err = self.results[company]
        self.assertEqual(err, "", f"{company}: {err}")
        return jobs

    def titles(self, company):
        return [j["title"] for j in self.jobs(company)]

    def test_every_rule_has_a_saved_page(self):
        rules = scrapers.load_rules()
        self.assertEqual(set(rules), set(SAVED_COMPANIES))
        for company, rule in rules.items():
            self.assertIn(rule["url"], SAVED, company)

    def test_yc(self):
        jobs = self.jobs("Measured")
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["url"],
                         "https://www.ycombinator.com/companies/measured/jobs/1X3gmkw-experienced-administrative-assistant")
        self.assertEqual(jobs[0]["location"], "Remote")
        self.assertEqual(self.titles("Emerge Career"), ["Student Success Coach"])

    def test_ellis_skips_nav_link_and_reads_location(self):
        jobs = self.jobs("Ellis")
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["location"], "New York, NY")
        self.assertTrue(jobs[1]["url"].endswith("/careers/senior-backend-engineer-data-infrastructure"))

    def test_lumu_one_entry_per_role(self):
        self.assertEqual(self.titles("Lumu"), ["Support Lead", "Backend Developer"])

    def test_ontop(self):
        j = self.jobs("OnTop")[0]
        self.assertEqual((j["title"], j["team"], j["location"]),
                         ("Customer Experience Engineering Lead", "Customer Success", "Remote"))

    def test_heru_ignores_page_level_button(self):
        jobs = self.jobs("Heru")
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[1]["location"], "CDMX / Remoto")
        self.assertEqual(jobs[0]["team"], "Ingeniería")

    def test_afriex_merges_tabs_and_locations(self):
        jobs = {j["title"]: j for j in self.jobs("Afriex")}
        self.assertEqual(set(jobs), {"Corporate FX Specialist (Relationship Management)",
                                     "Customer Support Associate"})
        self.assertEqual(jobs["Corporate FX Specialist (Relationship Management)"]["url"],
                         "https://www.afriex.com/careers")  # not the broken Google Form link
        self.assertEqual(jobs["Customer Support Associate"]["location"], "Côte d'Ivoire; Cameroon")

    def test_zoe_dedupes_layout_copies(self):
        jobs = self.jobs("Zoe Financial")
        self.assertEqual([j["title"] for j in jobs],
                         ["Social Media and Email Marketing Specialist", "Marketing Analyst"])
        self.assertEqual(jobs[1]["location"], "Bogotá, Colombia")

    def test_esusu_waits_for_late_loading_jobs(self):
        jobs = self.jobs("Esusu")
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["remote"], "yes")


class FallbackTests(unittest.TestCase):
    def test_failed_scrape_uses_spreadsheet_rows_and_is_flagged(self):
        def fake_scrape(companies, _route=None):
            ok = ([{"title": "Example role", "url": "https://example.com/job", "location": ""}], "")
            return {c: ((None, "Page timed out") if c == "Lumu" else ok) for c in companies}

        with mock.patch.object(scrapers, "scrape", side_effect=fake_scrape), \
             mock.patch.object(bj, "get_json", side_effect=OSError("offline")):
            jobs, status = bj.build()
        lumu = [s for s in status if s["company"] == "Lumu" and s["source"] == "scrape"][0]
        self.assertFalse(lumu["ok"])
        self.assertTrue(any(j["company"] == "Lumu" and j["source"] == "manual" for j in jobs))
        # A company that scraped fine doesn't also show its old spreadsheet rows.
        self.assertFalse(any(j["company"] == "Ellis" and j["source"] == "manual" for j in jobs))


SAVED_COMPANIES = ["Measured", "Emerge Career", "Ellis", "Lumu", "OnTop",
                   "Heru", "Afriex", "Zoe Financial", "Esusu"]

if __name__ == "__main__":
    unittest.main()
