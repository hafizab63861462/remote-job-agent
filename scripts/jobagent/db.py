"""SQLite state: jobs, status history, companies, runs. One file: data/jobs.db."""
import json
import sqlite3

from .util import DATA_DIR, DB_PATH, now_utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  job_key       TEXT UNIQUE NOT NULL,          -- company|title hash (dedupe across sources)
  url           TEXT NOT NULL,
  url_canonical TEXT,
  source        TEXT,
  title         TEXT,
  company       TEXT,
  location      TEXT,
  posted_at     TEXT,
  employment_type TEXT,
  salary_month_min INTEGER,
  salary_month_max INTEGER,
  salary_note   TEXT,
  eligibility   TEXT,
  eligibility_reason TEXT,
  score         INTEGER,
  breakdown     TEXT,      -- json
  matched       TEXT,      -- json list
  missing       TEXT,      -- json list
  flags         TEXT,      -- json list
  description   TEXT,      -- trimmed JD, read on demand only (jobs.py show)
  url_status    TEXT,      -- ok | dead | unverified | unchecked
  status        TEXT DEFAULT 'new',  -- new|shortlisted|applied|interview|offer|rejected|ignored|expired|filtered
  notes         TEXT,
  first_seen    TEXT,
  last_seen     TEXT,
  shown_on      TEXT       -- date it was presented in a daily report
);
CREATE INDEX IF NOT EXISTS ix_jobs_url ON jobs(url_canonical);
CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS status_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, status TEXT, note TEXT, at TEXT
);
CREATE TABLE IF NOT EXISTS companies (
  name_key TEXT PRIMARY KEY, name TEXT, website TEXT, careers_url TEXT, summary TEXT,
  hires_in_pakistan TEXT, legitimacy TEXT, red_flags TEXT, researched_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT,
  fetched INTEGER, new_jobs INTEGER, shown INTEGER, sources TEXT
);
"""


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH))
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    for col, typ in TRACKER_COLUMNS:
        if col not in have:  # migrate older databases in place
            con.execute("ALTER TABLE jobs ADD COLUMN %s %s" % (col, typ))
    return con


# application tracker ("sheet") columns
TRACKER_COLUMNS = (("applied_on", "TEXT"), ("resume_used", "TEXT"), ("salary_asked", "TEXT"),
                   ("follow_up_on", "TEXT"), ("applied_via", "TEXT"))


def get_by_key_or_url(con, key, url_c):
    row = con.execute("SELECT * FROM jobs WHERE job_key=?", (key,)).fetchone()
    if row is None and url_c:
        row = con.execute("SELECT * FROM jobs WHERE url_canonical=?", (url_c,)).fetchone()
    return row


def insert_job(con, job, key, url_c, sc, status="new"):
    ts = now_utc().isoformat()
    cur = con.execute(
        """INSERT INTO jobs (job_key,url,url_canonical,source,title,company,location,posted_at,employment_type,
           salary_month_min,salary_month_max,salary_note,eligibility,eligibility_reason,score,breakdown,matched,missing,flags,
           description,url_status,status,first_seen,last_seen)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (key, job["url"], url_c, job["source"], job["title"], job["company"], job["location"], job["posted_at"],
         job.get("employment_type"), sc["salary_month_min"], sc["salary_month_max"], sc["salary_note"],
         sc["eligibility"], sc["eligibility_reason"], sc["score"], json.dumps(sc["breakdown"]), json.dumps(sc["matched"]),
         json.dumps(sc["missing"]), json.dumps(sc["flags"]), job.get("description", ""), "unchecked", status, ts, ts),
    )
    return cur.lastrowid


def touch(con, job_id):
    con.execute("UPDATE jobs SET last_seen=? WHERE id=?", (now_utc().isoformat(), job_id))


def set_status(con, job_id, status, note=None):
    con.execute("UPDATE jobs SET status=?, notes=COALESCE(?, notes) WHERE id=?", (status, note, job_id))
    con.execute("INSERT INTO status_history (job_id,status,note,at) VALUES (?,?,?,?)", (job_id, status, note, now_utc().isoformat()))
