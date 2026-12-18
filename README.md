# Remote Job Agent

A personal, token-efficient remote job search system for Claude Code.

## Daily use

```bash
cd ~/projects/remote-job-agent && claude
```

Then type:

> Find today's remote jobs

Claude runs the `remote-job-search` skill. Python fetches and scores jobs from Remote OK, Remotive,
We Work Remotely, Himalayas, Jobicy and company career boards (Greenhouse/Lever/Ashby). It drops jobs
Pakistan can't take, skips anything already seen, checks links and shows the 10-20 best. Claude adds
LinkedIn/Wellfound jobs from public search results when needed. Results are saved to `reports/<date>.md`
and `data/jobs.db`.

### Follow-ups you can type

| Say | What happens |
|---|---|
| `Is #12 a good fit?` | score breakdown, gaps, eligibility evidence |
| `Research company #12` | product, careers page, Pakistan hiring, legitimacy |
| `Apply to #12` | tailored ATS resume (90+) + cover letter PDFs, form answers; submits only after your OK |
| `Find LinkedIn recruiters for #12` | names/profile URLs from public results |
| `Shortlist 12 15 18` / `I applied to #12` | status saved in SQLite |
| `Show my applications` | tracker sheet → `reports/applications_tracker.csv` |
| `What follow-ups are due?` | applications past their follow-up date |

Nothing is ever submitted or sent without your explicit approval.

## One-time setup

1. Install (see `INSTALL.md`). Needs only macOS's `python3` (3.9+) and Claude Code. No pip packages.
2. Put your private files in `config/` (gitignored, never committed): `config/me.md` (facts, contact, form and
   salary answers, rules) and `config/master_resume.md` (master resume, never overwritten). Answer the
   "Open questions" at the end of `me.md`.
3. Optional: edit `config/profile.json` (skills/weights, salary floor) and `config/search.json` (sources, companies, location rules).
4. Check feeds work: `python3 scripts/jobs.py companies --check` and `python3 scripts/jobs.py run`.

## CLI reference (`python3 scripts/jobs.py …`)

`run [--hours 24] [--limit 10] [--source remoteok] [--no-verify]` · `add` (JSON on stdin) · `show <id> [--full]` ·
`list [--status applied]` · `status <status> <ids…> [--note]` · `seen <url>` · `verify <ids>` · `rescore` ·
`company set|show <name>` · `companies [--check]` · `queries [group]` · `stats` · `export` · `appdir <id>` · `profile` ·
`sheet` · `followups` · `ats <id> <resume.html>` · `status applied <id> --resume … --salary … --via …` ·
`check-location "<text>"`

## Docs

- `docs/ARCHITECTURE.md`: design, data model, location logic, token budget
- `docs/GITHUB_RESEARCH.md`: the repositories evaluated and what was adopted or rejected
