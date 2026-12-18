# Architecture & token budget

## Layout

```
remote-job-agent/
├── CLAUDE.md                    # ~30 lines, auto-loaded: routing + token & safety rules
├── .claude/
│   ├── settings.json            # pre-approves jobs.py + WebSearch (fewer prompts), blocks reading data/
│   └── skills/
│       ├── remote-job-search/   # the daily workflow ("Find today's remote jobs")
│       ├── linkedin-job-search/ # compliant LinkedIn coverage + recruiter lookup
│       ├── job-match-analysis/  # explains the score, evaluates pasted JDs
│       ├── application-assistant/  # drafts only, never sends
│       └── company-research/    # legitimacy + Pakistan hiring check, cached in SQLite
├── config/
│   ├── profile.json             # you: skills (weighted), salary floor, titles, interests
│   ├── search.json              # sources, filters, location rules, ATS companies, web queries
│   ├── me.md                    # PRIVATE (gitignored): facts, contact, form/salary answers, rules
│   └── master_resume.md         # PRIVATE (gitignored): master resume, never overwritten
├── templates/                   # ATS-friendly resume + cover letter HTML templates
├── scripts/jobs.py              # CLI entry → scripts/jobagent/{sources,scoring,ats,db,cli,util}.py
├── scripts/to_pdf.sh            # HTML → PDF on macOS (Chrome headless or cupsfilter)
├── data/jobs.db                 # SQLite state (created on first run)
├── reports/YYYY-MM-DD.md        # daily results
├── applications/<id>-<slug>/    # drafts per job
├── tests/test_engine.py         # offline tests
└── docs/                        # not loaded during runs
```

## Why it is cheap on tokens

| Design choice | Effect |
|---|---|
| Fetching, filtering, dedupe, scoring, URL checks run in Python | Hundreds of listings never enter Claude's context |
| `jobs.py run` prints ~45 lines (20 jobs × 2 lines + counters) | A daily run reads ~2-3k tokens of tool output |
| Skills load on demand; only `remote-job-search` (~50 lines) on a normal day | Other skills cost nothing until used |
| `CLAUDE.md` forbids exploring the repo, reading data/reports/docs | No "let me look around" spend |
| `settings.json` denies `Read(./data/**)` and pre-allows the CLI | No accidental DB reads, fewer permission round-trips |
| JD text is read with `show <id>` (1,500 chars) and only for shortlisted jobs | WebFetch is the exception, capped at 5/run |
| Web searches capped at 6/run and only when APIs gave < 15 jobs | LinkedIn/Wellfound coverage without runaway searching |
| Everything persistent is in SQLite | Each day starts a fresh session with no history needed |

Tip: start each day with a fresh session (`claude` in the folder, or `/clear`), then say "Find today's remote jobs".

## Data model (SQLite)

- `jobs`: one row per unique job (`job_key` = hash of normalised company + title, plus canonical URL),
  score + breakdown, eligibility, salary (USD/month), status, notes, first/last seen, `shown_on`.
- `status_history`: every status change with note and timestamp.
- `companies`: research cache (summary, careers URL, Pakistan hiring evidence, legitimacy).
- `runs`: per-run counts and per-source results (spot broken feeds).

Application tracker columns on `jobs`: `applied_on`, `resume_used`, `salary_asked`, `applied_via`, `follow_up_on`
(added automatically to older databases). `status applied` refuses a second application to the same company + role.

Statuses: `new → shortlisted → applied → interview → offer`, or `rejected / ignored / expired`;
`filtered` = location-restricted / not remote (kept so it is never re-processed).

## Location eligibility logic (scripts/jobagent/scoring.py → classify_location)

0. Pakistan first: Lahore (on-site, hybrid or remote) → **eligible**; other Pakistani city → eligible if remote,
   excluded if on-site. Country-restricted or on-site roles abroad that offer relocation/visa → **relocation** tier.

1. Not remote / hybrid → excluded.
2. A restriction phrase ("US only", "must be located in the US", "authorized to work in the UK", "EU only",
   "LATAM only"...) → excluded, unless the location field itself says worldwide/Pakistan, or the JD also
   says "hire globally", which makes it **unclear** for review.
3. Location says worldwide / anywhere / Pakistan / UTC+5 → **eligible**, unless the JD shows country-specific
   hints (401(k), "U.S.-based employees", "candidates located in Canada") → **unclear** (aggregators mislabel these).
4. Location lists only specific countries/regions (USA, Europe, Vietnam, Egypt...) → excluded.
5. APAC / EMEA / Asia / "international" / "work from anywhere" in JD → **likely**.
6. Just "Remote" → **unclear** (Claude checks the top ones).

All phrase lists live in `config/search.json → location_rules`, so you can tune them without code.

## Extending

- Add a company: append `{"name","ats","slug"}` to `search.json → companies`, then `jobs.py companies --check`.
- Add a source with an open API: write `fetch_<name>(url, cfg)` in `sources.py`, register it in `FETCHERS`,
  add it to `search.json → sources`, add a parser test.
- Change weights or skills: edit `config/profile.json`, then `jobs.py rescore`.
- Run tests: `python3 -m unittest discover -s tests`.
