"""Offline tests: python3 -m unittest discover -s tests   (no network needed)."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from jobagent import cli, db, sources  # noqa: E402
from jobagent.scoring import classify_location, job_key, parse_salary_text, score_job  # noqa: E402
from jobagent.util import load_config, now_utc  # noqa: E402

PROFILE, SEARCH = load_config()


def ago(hours):
    return (now_utc() - timedelta(hours=hours)).isoformat()


JD_GOOD = ("We are a fintech startup hiring globally. You will build our platform with Node.js, NestJS, TypeScript, "
           "React and Next.js on PostgreSQL, Redis and AWS Lambda. GraphQL and REST APIs, Docker, CI/CD. "
           "4+ years of experience. Salary $4,000 - $6,000 per month. Full-time.")


def J(**kw):
    base = {"source": "test", "title": "Senior Full Stack Engineer", "company": "Acme", "url": "https://acme.example/jobs/1",
            "location": "Worldwide", "posted_at": ago(10), "description": JD_GOOD, "employment_type": "full-time"}
    base.update(kw)
    return base


class LocationTests(unittest.TestCase):
    def check(self, loc, expect, jd=""):
        got, why = classify_location({"location": loc, "description": jd, "title": "Engineer"}, SEARCH)
        self.assertEqual(got, expect, "%r -> %s (%s)" % (loc, got, why))

    def test_rules(self):
        self.check("Worldwide", "eligible")
        self.check("Anywhere in the World", "eligible")
        self.check("Pakistan, India", "eligible")
        self.check("APAC", "likely")
        self.check("EMEA", "likely")
        self.check("", "unclear")
        self.check("Remote", "unclear")
        self.check("USA", "restricted")
        self.check("US, Canada", "restricted")
        self.check("Europe", "restricted")
        self.check("Vietnam", "restricted")
        self.check("Egypt", "restricted")
        self.check("LATAM", "restricted")
        self.check("Remote", "restricted", "Candidates must be located in the US.")
        self.check("Remote", "restricted", "You must be authorized to work in the United States")
        self.check("USA", "likely", "Work from anywhere in the world, we hire globally.")
        self.check("Remote", "unclear", "We are a US-based company but hire globally; work from anywhere.")
        self.check("Worldwide", "eligible", "US only benefits package")  # explicit location wins
        self.check("Anywhere in the World", "unclear", "Reddit offers benefits to U.S.-based employees, 401(k)")

    def test_not_remote(self):
        got, _ = classify_location({"location": "Berlin (Hybrid)", "description": "", "title": "Engineer", "remote": None}, SEARCH)
        self.assertIn(got, ("not_remote", "restricted"))


class ProfileRuleTests(unittest.TestCase):
    """Rules from the user's job-search brief."""

    def loc(self, location, jd="", remote=None, title="Senior Node.js Engineer"):
        return classify_location({"location": location, "description": jd, "title": title, "remote": remote}, SEARCH)[0]

    def test_location_priorities(self):
        self.assertEqual(self.loc("Lahore, Pakistan (On-site)", remote=False), "eligible")
        self.assertEqual(self.loc("Lahore - Hybrid"), "eligible")
        self.assertEqual(self.loc("Karachi, Pakistan", remote=False), "not_remote")
        self.assertEqual(self.loc("Karachi (Remote)"), "eligible")
        self.assertEqual(self.loc("Berlin, Germany", "We offer a relocation package and visa sponsorship."), "relocation")
        self.assertEqual(self.loc("Berlin, Germany", "Relocation package. We are unable to sponsor visas."), "restricted")
        self.assertEqual(self.loc("Remote", "Must be authorized to work in the US. Relocation support."), "restricted")
        self.assertEqual(self.loc("Anywhere in the World", title="Senior Software Engineer (Argentina)"), "restricted")

    def test_salary_floors(self):
        lahore = J(location="Lahore, Pakistan", description=JD_GOOD.replace("$4,000 - $6,000 per month", "PKR 150,000 - 180,000 per month"))
        s = score_job(lahore, PROFILE, SEARCH)
        self.assertEqual(s["breakdown"]["salary"], 0)
        self.assertTrue(any("PKR 200,000" in f for f in s["flags"]), s["flags"])
        s = score_job(J(location="Lahore", description=JD_GOOD.replace("$4,000 - $6,000 per month", "Rs. 250,000 per month")), PROFILE, SEARCH)
        self.assertEqual(s["breakdown"]["salary"], 10)
        s = score_job(J(description=JD_GOOD.replace("$4,000 - $6,000 per month", "$8/hour")), PROFILE, SEARCH)
        self.assertTrue(any("hourly" in f for f in s["flags"]), s["flags"])
        gov = J(company="PITB", location="Lahore", description=JD_GOOD.replace("$4,000 - $6,000 per month", "PKR 90,000 per month") + " Government of the Punjab.")
        self.assertEqual(score_job(gov, PROFILE, SEARCH)["breakdown"]["salary"], 10)

    def test_years_not_currency(self):
        self.assertEqual(parse_salary_text("5 years 3 months of experience")[:2], (None, None))

    def test_types_and_titles(self):
        self.assertEqual(score_job(J(employment_type="part-time"), PROFILE, SEARCH)["breakdown"]["employment_type"], 5)
        self.assertEqual(score_job(J(title="Senior SDET"), PROFILE, SEARCH)["breakdown"]["title_relevance"], 3)
        self.assertEqual(score_job(J(title="MERN Stack Team Lead"), PROFILE, SEARCH)["breakdown"]["title_relevance"], 5)
        self.assertLess(score_job(J(title="Senior Machine Learning Engineer", description="PyTorch, machine learning models, Python."), PROFILE, SEARCH)["score"], 55)

    def test_ats(self):
        from jobagent.ats import ats_report
        out = ats_report("Node.js NestJS PostgreSQL Kafka and RAG pipelines, agile", "Node.js and NestJS with PostgreSQL. Agile.", PROFILE)
        self.assertIn("80%", out.splitlines()[0])
        self.assertIn("kafka", out)
        self.assertIn("NO experience", out)
        self.assertIn("rag", out.split("NO experience")[1])


class SalaryTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_salary_text("Pay: $120k - $150k per year")[:2], (10000, 12500))
        self.assertEqual(parse_salary_text("$4,000 - $6,000 per month")[:2], (4000, 6000))
        self.assertEqual(parse_salary_text("USD 40/hour")[:2], (6400, 6400))
        self.assertEqual(parse_salary_text("$80-100k")[:2], (6667, 8333))
        self.assertEqual(parse_salary_text("We raised $25M in funding")[:2], (None, None))
        lo, hi, note = parse_salary_text("€60.000 - €70.000 a year")
        self.assertTrue(5000 < lo < 6000 and "approx" in note)


class ScoreTests(unittest.TestCase):
    def test_strong_match(self):
        s = score_job(J(), PROFILE, SEARCH)
        self.assertGreaterEqual(s["score"], 85, s)
        self.assertEqual(s["eligibility"], "eligible")
        self.assertEqual(s["breakdown"]["salary"], 10)

    def test_title_alone_is_not_enough(self):
        s = score_job(J(description="Our stack is Java, Spring Boot and Java microservices on Kubernetes. 8+ years of Java."), PROFILE, SEARCH)
        self.assertLess(s["score"], 55, s)
        self.assertTrue(any("java" in m for m in s["missing"]))

    def test_restricted_scores_zero(self):
        self.assertEqual(score_job(J(location="USA only"), PROFILE, SEARCH)["score"], 0)

    def test_low_salary_flag(self):
        s = score_job(J(description=JD_GOOD.replace("$4,000 - $6,000 per month", "$500 - $900 per month")), PROFILE, SEARCH)
        self.assertEqual(s["breakdown"]["salary"], 0)
        self.assertTrue(any("below" in f for f in s["flags"]))

    def test_experience(self):
        s = score_job(J(description=JD_GOOD.replace("4+ years", "10+ years")), PROFILE, SEARCH)
        self.assertEqual(s["breakdown"]["experience"], 2)

    def test_dedupe_key(self):
        self.assertEqual(job_key(J(title="Senior Full Stack Engineer (Remote)", company="Acme Inc.")),
                         job_key(J(title="Sr. Full-Stack Engineer", company="ACME")))


class SourceParserTests(unittest.TestCase):
    def setUp(self):
        self._json, self._get = sources._json, sources.http_get

    def tearDown(self):
        sources._json, sources.http_get = self._json, self._get

    def test_parsers(self):
        payloads = {
            "remoteok": [{"legal": "notice"}, {"position": "Senior Node.js Developer", "company": "R", "url": "https://remoteok.com/remote-jobs/1",
                                               "location": "Worldwide", "date": ago(5), "description": "<p>Node</p>", "salary_min": 60000, "salary_max": 90000, "tags": ["node"]}],
            "remotive": {"jobs": [{"title": "Full Stack Dev", "company_name": "M", "url": "https://remotive.com/x", "candidate_required_location": "Worldwide",
                                   "publication_date": "2026-12-16T10:00:00", "description": "x", "job_type": "full_time", "salary": "$5k/month"}]},
            "himalayas": {"jobs": [{"title": "Backend Engineer", "companyName": "H", "applicationLink": "https://himalayas.app/x", "locationRestrictions": ["Pakistan"],
                                    "pubDate": 1765900000, "description": "x", "minSalary": 50000, "maxSalary": 70000, "currency": "USD"}]},
            "jobicy": {"jobs": [{"jobTitle": "React Developer", "companyName": "J", "url": "https://jobicy.com/x", "jobGeo": "Anywhere", "pubDate": "2026-12-16 10:00:00",
                                 "jobDescription": "x", "annualSalaryMin": 40000, "annualSalaryMax": 60000, "salaryCurrency": "USD", "jobType": ["full-time"]}]},
            "greenhouse": {"jobs": [{"title": "Software Engineer", "absolute_url": "https://boards.greenhouse.io/x/jobs/1", "location": {"name": "Remote"}, "first_published": ago(3), "content": "&lt;p&gt;TS&lt;/p&gt;"}]},
            "lever": [{"text": "Senior Backend Engineer", "hostedUrl": "https://jobs.lever.co/x/1", "categories": {"location": "Remote", "commitment": "Full-time"}, "createdAt": 1765900000000, "descriptionPlain": "Node", "workplaceType": "remote"}],
            "ashby": {"jobs": [{"title": "AI Engineer", "jobUrl": "https://jobs.ashbyhq.com/x/1", "location": "Remote", "isRemote": True, "publishedAt": ago(2), "descriptionPlain": "LLM", "employmentType": "FullTime",
                                "compensation": {"compensationTierSummary": "$150K - $180K"}}]},
        }
        for name in ("remoteok", "remotive", "himalayas", "jobicy"):
            sources._json = lambda url, cfg, n=name: payloads[n]
            got = sources.FETCHERS[name]("u", SEARCH)
            self.assertEqual(len(got), 1, name)
            self.assertTrue(got[0]["title"] and got[0]["url"].startswith("https"), name)
            self.assertIsNotNone(got[0]["posted_at"], name)
        for ats in ("greenhouse", "lever", "ashby"):
            sources._json = lambda url, cfg, a=ats: payloads[a]
            got = sources.fetch_company({"name": "Co", "ats": ats, "slug": "co"}, SEARCH)
            self.assertEqual(len(got), 1, ats)
            self.assertTrue(got[0]["remote"], ats)
        rss = ("<rss><channel><item><title>Globex: Senior Full-Stack Engineer</title><link>https://weworkremotely.com/remote-jobs/globex-1</link>"
               "<pubDate>Tue, 16 Dec 2026 10:00:00 +0000</pubDate><region>Anywhere in the World</region><type>Full-Time</type>"
               "<description>&lt;p&gt;Node and React&lt;/p&gt;</description></item></channel></rss>")
        sources.http_get = lambda *a, **k: (200, rss)
        got = sources.fetch_weworkremotely("u", SEARCH)
        self.assertEqual((got[0]["company"], got[0]["title"]), ("Globex", "Senior Full-Stack Engineer"))


class PipelineTests(unittest.TestCase):
    def test_run_and_add_and_dedupe(self):
        tmp = Path(tempfile.mkdtemp())
        db.DB_PATH, db.DATA_DIR, cli.REPORTS_DIR = tmp / "jobs.db", tmp, tmp / "reports"
        fixture = [
            J(),
            J(title="Sr. Full-Stack Engineer (Remote)", company="ACME Inc", url="https://other.example/acme"),  # dup
            J(title="Senior Backend Engineer", company="Globex", url="https://g.example/1", location="USA", description=JD_GOOD.replace("hiring globally", "growing fast")),     # restricted
            J(title="Account Executive", company="Sales Co", url="https://s.example/1"),                       # off-title
            J(title="Node.js Developer", company="Old Co", url="https://o.example/1", posted_at=ago(24 * 40)),  # too old
            J(title="Senior Node.js Developer", company="Initech", url="https://i.example/1", location="Remote"),
        ]
        fx = tmp / "fx.json"
        fx.write_text(json.dumps(fixture))
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["run", "--offline", str(fx)])
        out = buf.getvalue()
        self.assertIn("NEW 2", out, out)
        self.assertIn("location-restricted 1", out)
        self.assertIn("off-title 1", out)
        self.assertIn("too old 1", out)
        buf = io.StringIO()
        with redirect_stdout(buf):  # second run: everything already seen
            cli.main(["run", "--offline", str(fx)])
        self.assertIn("NEW 0", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["add", "--json", json.dumps([J(company="Umbrella", url="https://www.linkedin.com/jobs/view/123?trk=x", location="Pakistan")])])
            cli.main(["seen", "https://www.linkedin.com/jobs/view/123"])
            cli.main(["status", "shortlisted", "1", "--note", "great fit"])
            cli.main(["stats"])
            cli.main(["status", "applied", "1", "--resume", "Hafiz_Abdullah_Resume.pdf", "--salary", "USD 2000", "--via", "company site"])
            cli.main(["sheet"])
        out = buf.getvalue()
        self.assertIn("follow up", out)
        self.assertIn("1 applications", out)
        # a second listing of the same role at the same company must not be marked applied twice
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            cli.main(["add", "--json", json.dumps([J(title="Full Stack Engineer, Senior", company="Acme Ltd", url="https://jobs.acme.example/99", location="Pakistan")])])
            rows = db.connect().execute("SELECT id FROM jobs WHERE url_canonical LIKE '%/99'").fetchall()
            cli.main(["status", "applied", str(rows[0][0])] if rows else ["stats"])
        self.assertTrue(rows, buf2.getvalue())
        self.assertIn("NOT updated", buf2.getvalue())
        self.assertIn("ADDED 1", out)
        self.assertIn("seen #", out)
        self.assertIn("shortlisted", out)


if __name__ == "__main__":
    unittest.main()
