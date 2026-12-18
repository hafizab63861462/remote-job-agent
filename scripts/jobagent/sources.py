"""Job sources that offer public, documented feeds or APIs.

No scraping of logged-in pages, no CAPTCHA handling, no auth bypass. LinkedIn and
Wellfound have no open job API, so those are covered by Claude's WebSearch step
(see .claude/skills/linkedin-job-search) and added with `jobs.py add`.
"""
import json
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from .util import clean_text, http_get, parse_date

DESC_LIMIT = 6000  # chars kept per job for scoring; never printed in full


def _job(source, title, company, url, location="", posted=None, description="", employment_type="",
         salary_min=None, salary_max=None, salary_text="", remote=None, tags=None):
    dt = parse_date(posted)
    return {
        "source": source,
        "title": clean_text(title),
        "company": clean_text(company),
        "url": (url or "").strip(),
        "location": clean_text(location),
        "posted_at": dt.isoformat() if dt else None,
        "description": clean_text(description, DESC_LIMIT),
        "employment_type": clean_text(employment_type).lower(),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_text": clean_text(salary_text),
        "remote": remote,
        "tags": [clean_text(t).lower() for t in (tags or []) if t],
    }


def _num(v):
    try:
        n = float(v)
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def _json(url, cfg):
    status, body = http_get(url, timeout=cfg["run"]["http_timeout_sec"], user_agent=cfg["run"]["user_agent"])
    if status != 200:
        raise RuntimeError("HTTP %s %s" % (status, body[:160] if status == 0 else ""))
    return json.loads(body)


# ---------------------------------------------------------------- boards

def fetch_remoteok(url, cfg):
    data = _json(url, cfg)
    out = []
    for j in data if isinstance(data, list) else []:
        if not isinstance(j, dict) or not j.get("position"):
            continue  # first element is the legal notice
        out.append(_job("remoteok", j.get("position"), j.get("company"), j.get("url") or j.get("apply_url"),
                        j.get("location"), j.get("date") or j.get("epoch"), j.get("description"),
                        salary_min=_num(j.get("salary_min")), salary_max=_num(j.get("salary_max")),
                        remote=True, tags=j.get("tags")))
    return out


def fetch_remotive(url, cfg):
    data = _json(url, cfg)
    out = []
    for j in data.get("jobs", []):
        out.append(_job("remotive", j.get("title"), j.get("company_name"), j.get("url"),
                        j.get("candidate_required_location"), j.get("publication_date"), j.get("description"),
                        j.get("job_type"), salary_text=j.get("salary") or "", remote=True, tags=j.get("tags")))
    return out


def fetch_weworkremotely(url, cfg):
    status, body = http_get(url, timeout=cfg["run"]["http_timeout_sec"], user_agent=cfg["run"]["user_agent"])
    if status != 200:
        raise RuntimeError("HTTP %s" % status)
    root = ET.fromstring(body.encode("utf-8"))
    out = []
    for item in root.iter("item"):
        g = lambda tag: (item.findtext(tag) or "").strip()  # noqa: E731
        raw_title = g("title")
        company, _, title = raw_title.partition(":") if ":" in raw_title else ("", "", raw_title)
        out.append(_job("weworkremotely", title.strip() or raw_title, company.strip(), g("link"),
                        g("region") or g("country"), g("pubDate"), g("description"), g("type"), remote=True,
                        tags=[g("category")]))
    return out


def fetch_himalayas(url, cfg):
    data = _json(url, cfg)
    out = []
    for j in data.get("jobs", []):
        loc = j.get("locationRestrictions") or []
        loc = ", ".join(x if isinstance(x, str) else (x.get("name") or "") for x in loc) if isinstance(loc, list) else str(loc)
        cur = (j.get("currency") or "USD").upper()
        smin, smax = (_num(j.get("minSalary")), _num(j.get("maxSalary"))) if cur == "USD" else (None, None)
        out.append(_job("himalayas", j.get("title"), j.get("companyName"), j.get("applicationLink") or j.get("guid"),
                        loc or "Worldwide", j.get("pubDate"), j.get("description") or j.get("excerpt"),
                        j.get("employmentType"), salary_min=smin, salary_max=smax,
                        salary_text="" if cur == "USD" else "%s %s-%s" % (cur, j.get("minSalary"), j.get("maxSalary")),
                        remote=True, tags=(j.get("categories") or []) + (j.get("seniority") or [])))
    return out


def fetch_jobicy(url, cfg):
    data = _json(url, cfg)
    out = []
    for j in data.get("jobs", []):
        cur = (j.get("salaryCurrency") or "USD").upper()
        period = (j.get("salaryPeriod") or "yearly").lower()
        mult = 12 if period.startswith("month") else (2080 if period.startswith("hour") else 1)
        smin = _num(j.get("annualSalaryMin") or j.get("salaryMin"))
        smax = _num(j.get("annualSalaryMax") or j.get("salaryMax"))
        if cur != "USD":
            smin = smax = None
        else:
            smin = smin * mult if smin and not j.get("annualSalaryMin") else smin
            smax = smax * mult if smax and not j.get("annualSalaryMax") else smax
        etype = j.get("jobType")
        out.append(_job("jobicy", j.get("jobTitle"), j.get("companyName"), j.get("url"), j.get("jobGeo"),
                        j.get("pubDate"), j.get("jobDescription") or j.get("jobExcerpt"),
                        ", ".join(etype) if isinstance(etype, list) else etype,
                        salary_min=smin, salary_max=smax, remote=True, tags=j.get("jobIndustry")))
    return out


# ---------------------------------------------------------------- company ATS boards (public APIs)

def ats_url(ats, slug):
    return {
        "greenhouse": "https://boards-api.greenhouse.io/v1/boards/%s/jobs?content=true" % slug,
        "lever": "https://api.lever.co/v0/postings/%s?mode=json" % slug,
        "ashby": "https://api.ashbyhq.com/posting-api/job-board/%s?includeCompensation=true" % slug,
    }[ats]


def fetch_company(company, cfg):
    ats, slug, name = company["ats"], company["slug"], company["name"]
    data = _json(ats_url(ats, slug), cfg)
    out = []
    if ats == "greenhouse":
        for j in data.get("jobs", []):
            loc = (j.get("location") or {}).get("name", "")
            out.append(_job("greenhouse", j.get("title"), name, j.get("absolute_url"), loc,
                            j.get("first_published") or j.get("updated_at"), j.get("content"),
                            remote=("remote" in loc.lower()) or None))
    elif ats == "lever":
        for j in data if isinstance(data, list) else []:
            cat = j.get("categories") or {}
            loc = ", ".join(cat.get("allLocations") or []) or cat.get("location") or ""
            wpt = (j.get("workplaceType") or "").lower()
            out.append(_job("lever", j.get("text"), name, j.get("hostedUrl"), loc, j.get("createdAt"),
                            j.get("descriptionPlain") or j.get("description"), cat.get("commitment"),
                            remote=(wpt == "remote") if wpt else (("remote" in loc.lower()) or None)))
    elif ats == "ashby":
        for j in data.get("jobs", []):
            locs = [j.get("location") or ""] + [s.get("location", "") for s in (j.get("secondaryLocations") or []) if isinstance(s, dict)]
            wpt = (j.get("workplaceType") or "").lower()
            comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
            remote = (wpt == "remote") if wpt else bool(j.get("isRemote"))
            out.append(_job("ashby", j.get("title"), name, j.get("jobUrl") or j.get("applyUrl"),
                            ", ".join(x for x in locs if x), j.get("publishedAt"),
                            j.get("descriptionPlain") or j.get("descriptionHtml"), j.get("employmentType"),
                            salary_text=comp, remote=remote))
    return out


FETCHERS = {
    "remoteok": fetch_remoteok,
    "remotive": fetch_remotive,
    "weworkremotely": fetch_weworkremotely,
    "himalayas": fetch_himalayas,
    "jobicy": fetch_jobicy,
}


def fetch_all(cfg, only=None):
    """Fetch every enabled source in parallel. Returns (jobs, report) where report maps source -> count or error."""
    tasks = []
    for name, src in cfg["sources"].items():
        if not src.get("enabled") or (only and name not in only):
            continue
        if name == "ats_companies":
            for c in cfg.get("companies", []):
                if c.get("enabled", True):
                    tasks.append(("%s:%s" % (c["ats"], c["slug"]), fetch_company, c))
        elif name in FETCHERS:
            for u in src.get("urls", []):
                tasks.append((name, FETCHERS[name], u))
    jobs, report = [], {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [(label, pool.submit(fn, arg, cfg)) for label, fn, arg in tasks]
        for label, fut in futs:
            try:
                got = fut.result()
                jobs.extend(got)
                prev = report.get(label, 0)
                report[label] = (prev if isinstance(prev, int) else 0) + len(got)
            except Exception as e:  # noqa: BLE001
                report[label] = "ERROR %s" % str(e)[:120]
    return jobs, report
