"""jobs.py - the token-cheap engine behind the Claude Code skills.

Every command prints a SHORT summary. Raw listings never reach Claude's context
unless asked for with `show <id>`.
"""
import argparse
import csv
from datetime import timedelta
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from . import db
from .scoring import classify_location, job_key, norm_company, score_job, title_allowed
from .sources import ats_url, fetch_all
from .util import APPS_DIR, REPORTS_DIR, age_hours, canonical_url, clean_text, http_get, load_config, now_utc, parse_date

CLOSED_PHRASES = ("no longer accepting applications", "this job is no longer available", "position has been filled",
                  "job has expired", "this job posting has expired", "no longer open", "job is closed", "posting is closed",
                  "this position is closed", "job not found")


# ------------------------------------------------------------------ helpers

def _money(lo, hi):
    if not hi:
        return "salary n/a"
    f = lambda v: ("%.1fk" % (v / 1000.0)).replace(".0k", "k") if v >= 1000 else str(int(v))  # noqa: E731
    return "$%s/mo" % f(hi) if lo == hi else "$%s-%s/mo" % (f(lo), f(hi))


def _age(posted):
    h = age_hours(parse_date(posted))
    if h is None:
        return "date?"
    return "%dh" % h if h < 48 else "%dd" % (h // 24)


def _row_line(r):
    return "#%-4d [%2d] %s - %s | %s | %s | %s | %s" % (
        r["id"], r["score"], r["title"][:60], r["company"][:28], r["eligibility"], _money(r["salary_month_min"], r["salary_month_max"]),
        _age(r["posted_at"]), r["source"])


def verify_url(url, cfg):
    """ok | dead | unverified. Never logs in, never retries around bot walls."""
    t, ua = min(cfg["run"]["http_timeout_sec"], 15), cfg["run"]["user_agent"]
    if "linkedin.com" in url:
        return "unverified"  # LinkedIn blocks automated checks; open it yourself
    status, body = http_get(url, timeout=t, user_agent=ua, max_bytes=400_000)
    if status in (404, 410):
        return "dead"
    if 200 <= status < 400:
        low = body.lower()
        if any(p in low for p in CLOSED_PHRASES):
            return "dead"
        return "ok"
    return "unverified"


# ------------------------------------------------------------------ commands

def cmd_profile(args, profile, search):
    p = profile
    sal = p["salary"]
    print("PROFILE: %s | %s yrs | %s, %s (%s) | available %s" % (p["headline"], p["years_experience"], p["location"]["city"],
                                                   p["location"]["country"], p["location"]["timezone"], p["availability"]))
    print("WANTS: %s | %s" % (p["work_mode"], "/".join(p["employment_types"])))
    print("FLOORS: remote USD %s/mo | local PKR %s/mo | hourly > USD %s | fixed > USD %s | Punjab govt: any salary" % (
        sal["min_usd_month_remote"], format(sal["min_pkr_month_local"], ","), sal["min_usd_hour"], sal["min_usd_fixed_price"]))
    print("LOCATION PRIORITY: " + " | ".join(p["location_priority"]))
    print("TITLES: " + "; ".join(p["priority_titles"]) + " | secondary: " + "; ".join(p["secondary_titles"]))
    print("NO EXPERIENCE (never claim): " + ", ".join(p["no_experience"]))
    print("SKILLS: " + ", ".join(s["name"] for s in p["skills"]))
    print("INTERESTS: " + ", ".join(p["interests"]))
    r = search["run"]
    print("RUN: fresh<=%sh, max age %sd, show top %s with score>=%s" % (r["fresh_hours"], r["max_age_days"], r["target_results"], r["min_score_to_show"]))


def ingest(con, raw_jobs, profile, search, counters, default_source="web"):
    """Filter, dedupe, score, store. Returns list of new row ids."""
    max_age_h = search["run"]["max_age_days"] * 24
    best = {}
    for j in raw_jobs:
        j.setdefault("source", default_source)
        for k in ("title", "company", "url", "location", "description", "employment_type", "salary_text"):
            j[k] = clean_text(j.get(k)) if k != "description" else clean_text(j.get(k), 6000)
        if not j["title"] or not j["url"].startswith("http"):
            counters["invalid"] += 1
            continue
        if not title_allowed(j["title"], search):
            counters["off_title"] += 1
            continue
        dt = parse_date(j.get("posted_at"))
        j["posted_at"] = dt.isoformat() if dt else None
        h = age_hours(dt)
        if h is not None and h > max_age_h:
            counters["too_old"] += 1
            continue
        key = job_key(j)
        richer = len(j.get("description", "")) + (500 if j.get("salary_min") or j.get("salary_text") else 0)
        if key in best:
            counters["dup_in_run"] += 1
            if richer <= best[key][0]:
                continue
        best[key] = (richer, j)
    new_ids = []
    for key, (_, j) in best.items():
        url_c = canonical_url(j["url"])
        row = db.get_by_key_or_url(con, key, url_c)
        if row is not None:
            db.touch(con, row["id"])
            counters["already_seen"] += 1
            continue
        sc = score_job(j, profile, search)
        if sc["eligibility"] in ("restricted", "not_remote"):
            db.insert_job(con, j, key, url_c, sc, status="filtered")
            counters["location_blocked"] += 1
            continue
        new_ids.append(db.insert_job(con, j, key, url_c, sc))
        counters["new"] += 1
    con.commit()
    return new_ids


def _new_counters():
    return {k: 0 for k in ("invalid", "off_title", "too_old", "dup_in_run", "already_seen", "location_blocked", "new")}


def cmd_run(args, profile, search):
    run = search["run"]
    if args.hours:
        run["fresh_hours"] = args.hours
    limit = args.limit or run["target_results"]
    con = db.connect()
    started = now_utc().isoformat()

    if args.offline:
        with open(args.offline, encoding="utf-8") as f:
            raw = json.load(f)
        report = {"offline-fixture": len(raw)}
    else:
        raw, report = fetch_all(search, only=set(args.source) if args.source else None)

    counters = _new_counters()
    ingest(con, raw, profile, search, counters)

    # candidates: anything new (this run or earlier) not yet shown, fresh enough, above threshold
    max_age_h = run["max_age_days"] * 24
    rows = con.execute("SELECT * FROM jobs WHERE status='new' AND shown_on IS NULL AND score>=? ORDER BY score DESC",
                       (run["min_score_to_show"],)).fetchall()
    rows = [r for r in rows if (age_hours(parse_date(r["posted_at"])) or 0) <= max_age_h]

    def sort_key(r):
        h = age_hours(parse_date(r["posted_at"]))
        fresh = 1 if (h is not None and h <= run["fresh_hours"]) else 0
        return (-(r["score"] + 4 * fresh), h if h is not None else 9e9)
    rows.sort(key=sort_key)

    # verify application URLs of the top slice
    shown = []
    if not args.no_verify and not args.offline:
        top = rows[: run["verify_top_urls"]]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda r: verify_url(r["url"], search), top))
        for r, st in zip(top, results):
            con.execute("UPDATE jobs SET url_status=? WHERE id=?", (st, r["id"]))
            if st == "dead":
                db.set_status(con, r["id"], "expired", "URL dead at verify")
        con.commit()
    for r in rows:
        r2 = con.execute("SELECT * FROM jobs WHERE id=?", (r["id"],)).fetchone()
        if r2["status"] == "new":
            shown.append(r2)
        if len(shown) >= limit:
            break

    today = now_utc().date().isoformat()
    for r in shown:
        con.execute("UPDATE jobs SET shown_on=? WHERE id=?", (today, r["id"]))
    con.execute("INSERT INTO runs (started_at,finished_at,fetched,new_jobs,shown,sources) VALUES (?,?,?,?,?,?)",
                (started, now_utc().isoformat(), len(raw), counters["new"], len(shown), json.dumps(report)))
    con.commit()
    path = write_report(shown, report, counters, today)

    # ---- compact console output (this is what Claude reads)
    errs = {k: v for k, v in report.items() if not isinstance(v, int)}
    oks = sum(v for v in report.values() if isinstance(v, int))
    print("FETCHED %d listings from %d feeds (%d feeds failed)" % (oks, len(report) - len(errs), len(errs)))
    for k, v in list(errs.items())[:8]:
        print("  ! %s: %s" % (k, v))
    print("FILTERED: off-title %(off_title)d | too old %(too_old)d | dup %(dup_in_run)d | seen before %(already_seen)d | "
          "location-restricted %(location_blocked)d | NEW %(new)d" % counters)
    if not shown:
        print("NO NEW MATCHES above score %s today." % run["min_score_to_show"])
    else:
        print("TOP %d (score | eligibility | salary | age | source):" % len(shown))
        for r in shown:
            print(_row_line(r))
            fl = json.loads(r["flags"] or "[]")
            miss = json.loads(r["missing"] or "[]")
            extra = ("  gaps: " + ", ".join(miss[:4]) if miss else "") + ("  flags: " + "; ".join(fl) if fl else "")
            print("      %s [url:%s]%s" % (r["url"], r["url_status"], extra))
    print("REPORT: %s" % path.relative_to(REPORTS_DIR.parent))


def write_report(rows, report, counters, today):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / ("%s.md" % today)
    n = 1
    while path.exists():
        n += 1
        path = REPORTS_DIR / ("%s-run%d.md" % (today, n))
    lines = ["# Remote jobs - %s" % today, "",
             "New: %(new)d | seen before: %(already_seen)d | location-restricted: %(location_blocked)d | off-title: %(off_title)d" % counters, "",
             "| # | Score | Title | Company | Eligibility | Salary | Posted | Matched | Gaps | Link |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        m = json.loads(r["matched"] or "[]")
        g = json.loads(r["missing"] or "[]")
        lines.append("| %d | %d | %s | %s | %s (%s) | %s | %s | %s | %s | [apply](%s) %s |" % (
            r["id"], r["score"], r["title"].replace("|", "/"), r["company"].replace("|", "/"), r["eligibility"],
            (r["eligibility_reason"] or "").replace("|", "/"), _money(r["salary_month_min"], r["salary_month_max"]), _age(r["posted_at"]),
            ", ".join(m[:5]), ", ".join(g[:3]) or "-", r["url"], "" if r["url_status"] == "ok" else "(%s)" % r["url_status"]))
    lines += ["", "## Sources", ""] + ["- %s: %s" % (k, v) for k, v in sorted(report.items())]
    lines += ["", "Data from Remote OK, Remotive, We Work Remotely, Himalayas, Jobicy and company ATS boards; open each link to apply at the source.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def cmd_add(args, profile, search):
    payload = args.json if args.json else sys.stdin.read()
    data = json.loads(payload)
    items = data if isinstance(data, list) else [data]
    con = db.connect()
    counters = _new_counters()
    before = {r[0] for r in con.execute("SELECT id FROM jobs")}
    ids = ingest(con, items, profile, search, counters, default_source=args.source)
    for i in ids:
        r = con.execute("SELECT * FROM jobs WHERE id=?", (i,)).fetchone()
        print(_row_line(r) + "  [%s]" % r["eligibility_reason"])
    print("ADDED %(new)d | seen before %(already_seen)d | location-restricted %(location_blocked)d | off-title %(off_title)d | invalid %(invalid)d" % counters)
    blocked = con.execute("SELECT id,title,company,eligibility_reason FROM jobs WHERE status='filtered' AND id NOT IN (%s)" %
                          ",".join(str(x) for x in before or [0])).fetchall()
    for b in blocked:
        print("  x #%d %s - %s: %s" % (b["id"], b["title"][:50], b["company"][:25], b["eligibility_reason"]))


def cmd_show(args, profile, search):
    con = db.connect()
    r = con.execute("SELECT * FROM jobs WHERE id=?", (args.id,)).fetchone()
    if not r:
        sys.exit("no job #%s" % args.id)
    print(_row_line(r))
    print("URL: %s [%s]  status: %s" % (r["url"], r["url_status"], r["status"]))
    print("Location: %s -> %s (%s)" % (r["location"] or "-", r["eligibility"], r["eligibility_reason"]))
    print("Type: %s | Salary: %s %s" % (r["employment_type"] or "?", _money(r["salary_month_min"], r["salary_month_max"]), r["salary_note"] or ""))
    print("Score breakdown: " + ", ".join("%s %s" % (k, v) for k, v in json.loads(r["breakdown"]).items()))
    print("Matched: " + ", ".join(json.loads(r["matched"])))
    print("Gaps: " + (", ".join(json.loads(r["missing"])) or "-") + " | Flags: " + ("; ".join(json.loads(r["flags"])) or "-"))
    if r["notes"]:
        print("Notes: " + r["notes"])
    lim = 6000 if args.full else 1500
    d = r["description"] or ""
    print("JD (%d/%d chars): %s" % (min(lim, len(d)), len(d), d[:lim]))


def cmd_list(args, profile, search):
    con = db.connect()
    q, p = "SELECT * FROM jobs WHERE 1=1", []
    if args.status:
        q += " AND status=?"
        p.append(args.status)
    else:
        q += " AND status NOT IN ('filtered','expired','ignored')"
    if args.min_score:
        q += " AND score>=?"
        p.append(args.min_score)
    q += " ORDER BY score DESC, id DESC LIMIT ?"
    p.append(args.limit)
    rows = con.execute(q, p).fetchall()
    for r in rows:
        print(_row_line(r) + "  {%s}" % r["status"])
    print("%d rows" % len(rows))


def _prior_application(con, row):
    """Another job at the same company with the same normalised title already applied to?"""
    from .scoring import norm_title
    for r in con.execute("SELECT id,title,company,applied_on FROM jobs WHERE status IN ('applied','interview','offer') AND id!=?", (row["id"],)):
        if norm_company(r["company"]) != norm_company(row["company"]):
            continue
        a, b = set(norm_title(r["title"]).split()), set(norm_title(row["title"]).split())
        if a and b and len(a & b) / float(len(a | b)) >= 0.6:  # same role, reworded
            return r
    return None


def cmd_status(args, profile, search):
    con = db.connect()
    today = now_utc().date()
    for i in args.ids:
        row = con.execute("SELECT * FROM jobs WHERE id=?", (i,)).fetchone()
        if not row:
            print("no job #%s" % i)
            continue
        if args.status == "applied":
            prev = _prior_application(con, row)
            if prev and not args.force:
                print("#%s NOT updated: already applied to #%d %s - %s on %s (no duplicate applications; --force to override)" % (
                    i, prev["id"], prev["title"], prev["company"], prev["applied_on"]))
                continue
            fu = (today + timedelta(days=args.follow_up_days)).isoformat()
            con.execute("UPDATE jobs SET applied_on=?, resume_used=COALESCE(?,resume_used), salary_asked=COALESCE(?,salary_asked), "
                        "applied_via=COALESCE(?,applied_via), follow_up_on=? WHERE id=?",
                        (today.isoformat(), args.resume, args.salary, args.via, fu, i))
        elif args.follow_up:
            con.execute("UPDATE jobs SET follow_up_on=? WHERE id=?", (args.follow_up, i))
        db.set_status(con, i, args.status, args.note)
        print("#%s -> %s%s" % (i, args.status, " (follow up %s)" % fu if args.status == "applied" else ""))
    con.commit()


SHEET_COLS = ("id", "company", "title", "url", "applied_on", "status", "salary_asked", "resume_used", "follow_up_on", "applied_via", "notes")


def cmd_sheet(args, profile, search):
    """Application tracker: CSV for Excel/Numbers/Google Sheets + short console view."""
    con = db.connect()
    rows = con.execute("SELECT %s FROM jobs WHERE applied_on IS NOT NULL OR status IN ('applied','interview','offer','rejected') "
                       "ORDER BY applied_on DESC, id DESC" % ",".join(SHEET_COLS)).fetchall()
    out = REPORTS_DIR / "applications_tracker.csv"
    REPORTS_DIR.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ID", "Company", "Role", "Link", "Date applied", "Status", "Salary", "Resume used", "Follow-up date", "Applied via", "Notes"])
        for r in rows:
            w.writerow(list(r))
    for r in rows[: args.limit]:
        print("#%-4d %s | %s - %s | %s | follow-up %s" % (r["id"], r["applied_on"] or "-", r["title"][:40], r["company"][:22],
                                                         r["status"], r["follow_up_on"] or "-"))
    print("%d applications -> %s" % (len(rows), out.relative_to(REPORTS_DIR.parent)))


def cmd_followups(args, profile, search):
    con = db.connect()
    today = now_utc().date().isoformat()
    rows = con.execute("SELECT id,title,company,applied_on,follow_up_on,status FROM jobs WHERE status IN ('applied','interview') "
                       "AND follow_up_on IS NOT NULL AND follow_up_on<=? ORDER BY follow_up_on", (today,)).fetchall()
    for r in rows:
        print("#%d %s - %s (%s %s, follow-up due %s)" % (r["id"], r["title"][:45], r["company"][:25], r["status"], r["applied_on"], r["follow_up_on"]))
    print("%d follow-ups due" % len(rows))


def cmd_ats(args, profile, search):
    from .ats import ats_report
    con = db.connect()
    row = con.execute("SELECT title,company,description FROM jobs WHERE id=?", (args.id,)).fetchone()
    if not row:
        sys.exit("no job #%s" % args.id)
    with open(args.resume, encoding="utf-8", errors="replace") as f:
        resume = f.read()
    print(ats_report(row["title"] + " " + (row["description"] or ""), resume, profile, target=args.target))


def cmd_seen(args, profile, search):
    con = db.connect()
    for u in args.urls:
        r = con.execute("SELECT id,status,score FROM jobs WHERE url_canonical=?", (canonical_url(u),)).fetchone()
        print("%s -> %s" % (u, "seen #%d (%s, score %d)" % (r["id"], r["status"], r["score"]) if r else "new"))


def cmd_verify(args, profile, search):
    con = db.connect()
    for i in args.ids:
        r = con.execute("SELECT id,url FROM jobs WHERE id=?", (i,)).fetchone()
        if not r:
            continue
        st = verify_url(r["url"], search)
        con.execute("UPDATE jobs SET url_status=? WHERE id=?", (st, i))
        if st == "dead":
            db.set_status(con, i, "expired", "URL dead at verify")
        print("#%s %s -> %s" % (i, r["url"], st))
    con.commit()


def cmd_rescore(args, profile, search):
    """Re-score stored jobs after you edit config (no network)."""
    con = db.connect()
    n = 0
    for r in con.execute("SELECT * FROM jobs WHERE status IN ('new','shortlisted','filtered')").fetchall():
        j = dict(r)
        j["salary_min"] = j["salary_max"] = None
        j["salary_text"] = ("$%s-%s per month" % (r["salary_month_min"], r["salary_month_max"])) if r["salary_month_max"] else ""
        sc = score_job(j, profile, search)
        st = r["status"]
        if st == "filtered" and sc["eligibility"] not in ("restricted", "not_remote"):
            st = "new"
        elif st == "new" and sc["eligibility"] in ("restricted", "not_remote"):
            st = "filtered"
        con.execute("UPDATE jobs SET score=?,breakdown=?,matched=?,missing=?,flags=?,eligibility=?,eligibility_reason=?,status=? WHERE id=?",
                    (sc["score"], json.dumps(sc["breakdown"]), json.dumps(sc["matched"]), json.dumps(sc["missing"]),
                     json.dumps(sc["flags"]), sc["eligibility"], sc["eligibility_reason"], st, r["id"]))
        n += 1
    con.commit()
    print("rescored %d jobs" % n)


def cmd_company(args, profile, search):
    con = db.connect()
    key = norm_company(args.name)
    if args.action == "show":
        r = con.execute("SELECT * FROM companies WHERE name_key=?", (key,)).fetchone()
        if not r:
            print("no research saved for %s" % args.name)
            return
        for k in r.keys():
            if r[k]:
                print("%s: %s" % (k, r[k]))
        return
    data = json.loads(args.json or sys.stdin.read())
    cols = ("website", "careers_url", "summary", "hires_in_pakistan", "legitimacy", "red_flags")
    con.execute("INSERT INTO companies (name_key,name,researched_at) VALUES (?,?,?) ON CONFLICT(name_key) DO UPDATE SET researched_at=excluded.researched_at",
                (key, args.name, now_utc().isoformat()))
    for c in cols:
        if c in data:
            con.execute("UPDATE companies SET %s=? WHERE name_key=?" % c, (str(data[c]), key))
    con.commit()
    print("saved company research: %s" % args.name)


def cmd_companies(args, profile, search):
    for c in search.get("companies", []):
        line = "%-14s %-10s %-12s" % (c["name"], c["ats"], c["slug"])
        if args.check:
            st, body = http_get(ats_url(c["ats"], c["slug"]), timeout=15, user_agent=search["run"]["user_agent"])
            n = "?"
            if st == 200:
                try:
                    d = json.loads(body)
                    n = len(d) if isinstance(d, list) else len(d.get("jobs", []))
                except ValueError:
                    pass
            line += " HTTP %s%s" % (st, " (%s jobs)" % n if st == 200 else " <- fix or remove this slug")
        print(line)


def cmd_stats(args, profile, search):
    con = db.connect()
    rows = con.execute("SELECT status, COUNT(*) n FROM jobs GROUP BY status ORDER BY n DESC").fetchall()
    print("JOBS: " + ", ".join("%s %d" % (r["status"], r["n"]) for r in rows) if rows else "JOBS: none yet")
    last = con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    if last:
        print("LAST RUN: %s | fetched %s | new %s | shown %s" % (last["finished_at"][:16], last["fetched"], last["new_jobs"], last["shown"]))
    act = con.execute("SELECT j.id,j.title,j.company,h.status,h.at FROM status_history h JOIN jobs j ON j.id=h.job_id "
                      "WHERE h.status IN ('shortlisted','applied','interview','offer') ORDER BY h.id DESC LIMIT 10").fetchall()
    for a in act:
        print("  #%d %s - %s: %s (%s)" % (a["id"], a["title"][:45], a["company"][:25], a["status"], a["at"][:10]))


def cmd_export(args, profile, search):
    con = db.connect()
    rows = con.execute("SELECT id,score,status,title,company,location,eligibility,salary_month_min,salary_month_max,posted_at,url,source,first_seen "
                       "FROM jobs WHERE status!='filtered' ORDER BY score DESC").fetchall()
    out = REPORTS_DIR / "jobs_export.csv"
    REPORTS_DIR.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(rows[0].keys() if rows else ["empty"])
        for r in rows:
            w.writerow(list(r))
    print("exported %d rows -> %s" % (len(rows), out.relative_to(REPORTS_DIR.parent)))


def cmd_appdir(args, profile, search):
    """Create applications/<id>-<company>/ and print its path (drafts live there)."""
    con = db.connect()
    r = con.execute("SELECT id,company,title FROM jobs WHERE id=?", (args.id,)).fetchone()
    if not r:
        sys.exit("no job #%s" % args.id)
    slug = re.sub(r"[^a-z0-9]+", "-", ("%s-%s" % (r["company"], r["title"])).lower()).strip("-")[:60]
    d = APPS_DIR / ("%d-%s" % (r["id"], slug))
    d.mkdir(parents=True, exist_ok=True)
    print(d.relative_to(APPS_DIR.parent))


def cmd_queries(args, profile, search):
    wq = search["web_queries"]
    groups = [args.group] if args.group else [k for k, v in wq.items() if isinstance(v, list)]
    for g in groups:
        for q in wq.get(g, []):
            print("%s: %s" % (g, q))
    print("budget: %s web searches per run" % wq.get("max_queries_per_run", 6))


def cmd_check_location(args, profile, search):
    print("%s (%s)" % classify_location({"location": args.text, "description": args.jd or ""}, search))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="jobs.py", description="Remote job agent engine (token-lean output).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("profile", help="one-screen profile summary")
    s = sub.add_parser("run", help="daily pipeline: fetch, filter, dedupe, score, verify, report")
    s.add_argument("--hours", type=int)
    s.add_argument("--limit", type=int)
    s.add_argument("--source", action="append", help="only this source (repeatable)")
    s.add_argument("--no-verify", action="store_true")
    s.add_argument("--offline", help="JSON fixture instead of network (testing)")
    s = sub.add_parser("add", help="add jobs found by Claude (JSON object/list on stdin or --json)")
    s.add_argument("--json")
    s.add_argument("--source", default="web")
    s = sub.add_parser("show")
    s.add_argument("id", type=int)
    s.add_argument("--full", action="store_true")
    s = sub.add_parser("list")
    s.add_argument("--status")
    s.add_argument("--min-score", type=int)
    s.add_argument("--limit", type=int, default=25)
    s = sub.add_parser("status", help="set status: shortlisted|applied|interview|offer|rejected|ignored")
    s.add_argument("status", choices=["new", "shortlisted", "applied", "interview", "offer", "rejected", "ignored", "expired"])
    s.add_argument("ids", type=int, nargs="+")
    s.add_argument("--note")
    s.add_argument("--resume", help="resume file used (applied)")
    s.add_argument("--salary", help="salary written on the form (applied)")
    s.add_argument("--via", help="channel: LinkedIn Easy Apply, company site, email... (applied)")
    s.add_argument("--follow-up-days", type=int, default=7)
    s.add_argument("--follow-up", help="set follow-up date YYYY-MM-DD")
    s.add_argument("--force", action="store_true", help="allow a second application to the same company+role")
    s = sub.add_parser("sheet", help="application tracker (CSV + summary)")
    s.add_argument("--limit", type=int, default=30)
    sub.add_parser("followups", help="applications whose follow-up date is due")
    s = sub.add_parser("ats", help="ATS keyword coverage of a resume vs a job (target 90+)")
    s.add_argument("id", type=int)
    s.add_argument("resume", help="resume file (.md/.html/.txt)")
    s.add_argument("--target", type=int, default=90)
    s = sub.add_parser("seen", help="was this URL already processed?")
    s.add_argument("urls", nargs="+")
    s = sub.add_parser("verify")
    s.add_argument("ids", type=int, nargs="+")
    sub.add_parser("rescore", help="re-score stored jobs after editing config")
    s = sub.add_parser("company", help="save/show company research")
    s.add_argument("action", choices=["set", "show"])
    s.add_argument("name")
    s.add_argument("--json")
    s = sub.add_parser("companies", help="list tracked ATS companies")
    s.add_argument("--check", action="store_true")
    sub.add_parser("stats")
    sub.add_parser("export", help="CSV of all non-filtered jobs")
    s = sub.add_parser("appdir", help="create the drafts folder for a job")
    s.add_argument("id", type=int)
    s = sub.add_parser("queries", help="web-search queries for LinkedIn/Wellfound/etc")
    s.add_argument("group", nargs="?", help="linkedin | pakistan | freelance | ats")
    s = sub.add_parser("check-location", help="debug location eligibility")
    s.add_argument("text")
    s.add_argument("--jd")
    args = ap.parse_args(argv)
    profile, search = load_config()
    {"profile": cmd_profile, "run": cmd_run, "add": cmd_add, "show": cmd_show, "list": cmd_list, "status": cmd_status,
     "seen": cmd_seen, "verify": cmd_verify, "rescore": cmd_rescore, "company": cmd_company, "companies": cmd_companies,
     "stats": cmd_stats, "export": cmd_export, "appdir": cmd_appdir, "queries": cmd_queries, "sheet": cmd_sheet, "followups": cmd_followups, "ats": cmd_ats, "check-location": cmd_check_location}[args.cmd](args, profile, search)
