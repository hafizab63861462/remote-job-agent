---
name: remote-job-search
description: Daily remote job discovery for the user's saved profile. Use when the user says "Find today's remote jobs", "find jobs", "new jobs today", "run the job search" or similar. Fetches open job APIs (Remote OK, Remotive, We Work Remotely, Himalayas, Jobicy, company ATS boards), adds LinkedIn/Wellfound via web search, filters out roles Pakistan cannot take, scores, dedupes, verifies links and shows the 10-20 best.
---

# Remote Job Search (daily run)

Stateless: everything needed is in `config/` and `data/jobs.db`. Do not read other files.

## Steps

1. **Run the engine** (one command, ~1-2 min, output is already compact):
   ```bash
   python3 scripts/jobs.py run
   ```
   It loads the profile, fetches all enabled feeds, drops off-title / >21-day-old / duplicate / already-seen /
   location-restricted jobs, scores the rest (see `job-match-analysis`), checks the top URLs, saves
   everything to SQLite and writes `reports/<date>.md`.
   If every feed fails, report the errors in one line each (on macOS an SSL error means: run
   `pip3 install certifi`) and continue with step 2.

2. **Fill gaps from the web** (sources with no open API). Only if step 1 gave fewer than 15 jobs, or the
   user asked for LinkedIn. Follow the `linkedin-job-search` skill: at most 6 WebSearch queries total,
   get the queries with `python3 scripts/jobs.py queries`.
   Add what you find with one call:
   ```bash
   python3 scripts/jobs.py add --source linkedin <<'JSON'
   [{"title":"...","company":"...","url":"...","location":"...","posted_at":"2026-12-16","description":"<snippet>","salary_text":""}]
   JSON
   ```
   The engine dedupes, filters and scores them the same way. Never add a job without its original URL.

3. **Check unclear eligibility** for the top 5 only when they say `unclear`: `python3 scripts/jobs.py show <id>`.
   If still unclear, one WebFetch of the job URL with the prompt "Quote any sentence about where candidates
   must live, work authorization, time zones, salary". Then
   - Pakistan excluded -> `python3 scripts/jobs.py status ignored <id> --note "US only per JD"`
   - Pakistan allowed -> mention it in the summary.

4. **Answer** with the engine's TOP list as a markdown table (id, score, title, company, eligibility, salary,
   age, link) plus at most 5 lines: best 3 picks and why, notable red flags, how many were filtered.
   Do not paste the full report, it is saved already.

5. **Offer next actions** in one line: "Shortlist: `jobs.py status shortlisted <ids>` · say 'prepare application for #id' · 'research company #id'."

## Rules

- Quality over quantity: show 10-20, never pad with jobs scoring < 55.
- Jobs posted in the last 72h rank first (the engine does this).
- Respect source terms: Remote OK and Remotive ask for a link back; the report links to each source.
- If the user asks for different hours/size: `jobs.py run --hours 24 --limit 10`.
- Already-processed URLs are skipped automatically; `jobs.py seen <url>` checks one by hand.
