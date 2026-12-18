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
| `Prepare application for #12` | match summary, gaps, message, cover letter, CV tweaks, outreach → `applications/` |
| `Find LinkedIn recruiters for #12` | names/profile URLs from public results |
| `Shortlist 12 15 18` / `I applied to #12` | status saved in SQLite |
| `Show my pipeline` | `jobs.py stats` / `jobs.py list --status applied` |

Nothing is ever submitted or sent without your explicit approval.

## One-time setup

1. Install (see `INSTALL.md`). Needs only macOS's `python3` (3.9+) and Claude Code. No pip packages.
2. Fill the `TODO`s in `config/cv.md` (real roles, dates, achievements). Drafts use only these facts.
3. Optional: edit `config/profile.json` (skills/weights, salary floor) and `config/search.json` (sources, companies, location rules).
4. Check feeds work: `python3 scripts/jobs.py companies --check` and `python3 scripts/jobs.py run`.

## CLI reference (`python3 scripts/jobs.py …`)

`run [--hours 24] [--limit 10] [--source remoteok] [--no-verify]` · `add` (JSON on stdin) · `show <id> [--full]` ·
`list [--status applied]` · `status <status> <ids…> [--note]` · `seen <url>` · `verify <ids>` · `rescore` ·
`company set|show <name>` · `companies [--check]` · `queries` · `stats` · `export` · `appdir <id>` · `profile` ·
`check-location "<text>"`

## Docs

- `docs/ARCHITECTURE.md`: design, data model, location logic, token budget
- `docs/GITHUB_RESEARCH.md`: the repositories evaluated and what was adopted or rejected
