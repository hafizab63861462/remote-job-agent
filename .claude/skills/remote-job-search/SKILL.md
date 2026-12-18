---
name: remote-job-search
description: Daily job discovery for the user's saved profile. Use when the user says "Find today's remote jobs", "find jobs", "new jobs today", "run the job search" or similar. Fetches open job APIs (Remote OK, Remotive, We Work Remotely, Himalayas, Jobicy, Greenhouse/Lever/Ashby boards), adds LinkedIn, Rozee, Indeed, Mercor, micro1, Torre, Punjab government and Workable/Breezy jobs via web search, keeps only roles a Lahore-based candidate can take, scores, dedupes, verifies links and shows the 10-20 best.
---

# Job Search (daily run)

Stateless. Everything needed is in `config/` and `data/jobs.db`. Do not read other files.

## Location priority (the engine enforces this)
1. Remote roles open to Pakistan → 2. Lahore on-site/hybrid → 3. other Pakistani cities, remote only →
4. international remote that accepts Pakistan (NL, PL, DE, UK, UAE, KSA, Europe, USA, Canada) →
5. relocation roles (Europe preferred). Anything that excludes Pakistan is dropped.

## Steps

1. **Run the engine** (one command, compact output):
   ```bash
   python3 scripts/jobs.py run
   ```
   Fetches feeds, drops off-title / >21 days / duplicates / already seen / location-excluded jobs, scores
   (see `job-match-analysis`), checks top URLs, saves to SQLite, writes `reports/<date>.md`.
   On a macOS SSL error: `pip3 install --user certifi`, then rerun.

2. **Web sources** (no open API). Get queries with `python3 scripts/jobs.py queries`. Stay within the
   printed budget; pick groups by need:
   - always: `pakistan` (Rozee, Indeed PK, Punjab government portals), the user's #2 priority
   - if fewer than 15 good jobs: `linkedin` (see `linkedin-job-search`), `ats` (Workable, Breezy, Ashby, Greenhouse, Lever, Wellfound)
   - weekly or on request: `freelance` (Mercor, micro1, Torre)
   Skip URLs that `python3 scripts/jobs.py seen <url>` reports as seen. Add results in one batch:
   ```bash
   python3 scripts/jobs.py add --source web <<'JSON'
   [{"title":"...","company":"...","url":"<original job URL>","location":"...","posted_at":"2026-12-16","description":"<snippet>","salary_text":"","employment_type":""}]
   JSON
   ```
   Never add a job without its original URL. Punjab government jobs: add even if the salary is low (exempt).

3. **Check `unclear` eligibility** for the top 5 only: `python3 scripts/jobs.py show <id>`; if still unclear, one
   WebFetch asking to "quote sentences about where candidates must live, work authorization, time zones, salary".
   Excludes Pakistan → `python3 scripts/jobs.py status ignored <id> --note "<reason>"`.

4. **Answer briefly**: a table (id, score, title, company, eligibility, salary, age, link), then ≤4 lines:
   best 3 picks, red flags (salary below floor, fees, unverified site), count filtered.

5. **Next actions** in one line: "Shortlist `jobs.py status shortlisted <ids>` · 'apply to #id' · 'research #id' · follow-ups due: `jobs.py followups`".

## Rules
- Quality over quantity: 10-20 jobs, never pad with scores < 55.
- Remote OK and Remotive require a link back; the report links each source.
- Different window/size: `jobs.py run --hours 24 --limit 10`.
