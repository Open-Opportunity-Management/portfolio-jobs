"""Offline tests: run each feed parser against saved samples of the real feeds.

Run:  python -m unittest discover tests
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_jobs as bj  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


class ParserTests(unittest.TestCase):
    def test_greenhouse(self):
        jobs = bj.parse_greenhouse(load("greenhouse.json"), "Paystand")
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["title"], "ABM & Digital Growth Manager")
        self.assertEqual(jobs[0]["team"], "")  # "Paystand" department is skipped
        self.assertEqual(jobs[1]["team"], "Sales")
        self.assertEqual(jobs[1]["posted"], "2026-10-20")
        self.assertTrue(jobs[0]["url"].startswith("https://paystand.com/job-listing/"))

    def test_lever(self):
        jobs = bj.parse_lever(load("lever.json"))
        self.assertEqual(len(jobs), 2)
        j = jobs[0]
        self.assertEqual(j["team"], "Sales")
        self.assertEqual(j["remote"], "yes")
        self.assertIn("Toronto", j["location"])
        self.assertRegex(j["posted"], r"^\d{4}-\d{2}-\d{2}$")

    def test_ashby_skips_unlisted_and_reads_onsite(self):
        jobs = bj.parse_ashby(load("ashby.json"))
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["remote"], "no")
        self.assertEqual(jobs[0]["location"], "New York City, San Francisco")
        self.assertEqual(jobs[1]["team"], "Software Engineering")

    def test_workable(self):
        jobs = bj.parse_workable(load("workable.json"), "loanwell")
        self.assertEqual(jobs[0]["location"], "Durham, North Carolina, United States")
        self.assertEqual(jobs[0]["remote"], "yes")

    def test_breezy(self):
        jobs = bj.parse_breezy(load("breezy.json"))
        self.assertEqual(jobs[0]["location"], "San Francisco, CA")
        self.assertEqual(jobs[0]["posted"], "2026-11-10")

    def test_workday(self):
        base = "https://cityblockhealth.wd1.myworkdayjobs.com/CityblockExternalCareerSite"
        jobs = bj.parse_workday(load("workday.json"), base)
        self.assertEqual(len(jobs), 3)
        self.assertEqual(jobs[0]["url"], base + "/job/USA/Platform-Engineer_R-1462")
        self.assertEqual(jobs[1]["remote"], "yes")  # "- REMOTE" in the title

    def test_workday_paging_uses_first_page_total(self):
        page1 = {"total": 25, "jobPostings": [{"title": f"Job {i}", "externalPath": f"/job/{i}"} for i in range(20)]}
        page2 = {"total": 0, "jobPostings": [{"title": f"Job {i}", "externalPath": f"/job/{i}"} for i in range(20, 25)]}
        with mock.patch.object(bj, "get_json", side_effect=[page1, page2]) as m:
            jobs = bj.fetch_workday("acme", workday_site="wd1/Careers")
        self.assertEqual(len(jobs), 25)
        self.assertEqual(m.call_count, 2)


class ClassifyTests(unittest.TestCase):
    def test_functions(self):
        cases = {
            ("Senior Platform Engineer", ""): "Engineering",
            ("Account Executive", ""): "Sales",
            ("Licensed Therapist (LCSW)", ""): "Clinical",
            ("Product Designer (UI/UX)", ""): "Design",
            ("Customer Experience Specialist", ""): "Customer Success",
            ("Tax Specialist", ""): "Finance",
            ("Patient Navigator", ""): "Clinical",
            ("Social Media Marketing Intern", ""): "Marketing",
            ("Something Unusual", "People"): "People",
        }
        for (title, team), expected in cases.items():
            self.assertEqual(bj.classify(title, team), expected, title)


class BuildTests(unittest.TestCase):
    def test_one_failing_feed_does_not_stop_the_rest(self):
        def fake_get_json(url, data=None):
            if "greenhouse" in url:
                return load("greenhouse.json")
            raise OSError("feed down")

        import scrapers
        no_scrape = lambda companies, _route=None: {c: (None, "skipped in test") for c in companies}
        with mock.patch.object(bj, "get_json", side_effect=fake_get_json), \
             mock.patch.object(scrapers, "scrape", side_effect=no_scrape):
            jobs, status = bj.build()
        ok = [s for s in status if s["ok"] and s["source"] == "greenhouse"]
        bad = [s for s in status if not s["ok"]]
        self.assertTrue(ok and bad)
        self.assertTrue(any(j["source"] == "manual" for j in jobs))
        self.assertFalse(any(j["company"] == "Howdy" for j in jobs))

    def test_manual_rows_need_a_real_link(self):
        info = {"company": "Acme"}
        self.assertIsNone(bj.make_job(info, {"title": "X", "url": "mailto:jobs@acme.com"}, "manual"))
        self.assertIsNotNone(bj.make_job(info, {"title": "X", "url": "https://acme.com/jobs"}, "manual"))


if __name__ == "__main__":
    unittest.main()
