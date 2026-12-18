---
name: linkedin-job-search
description: Find LinkedIn job listings, recruiters and hiring managers for the user's profile using only permitted access (public search results, LinkedIn job-alert emails, links the user pastes). Use when the user asks for LinkedIn jobs, recruiters, hiring managers, or when remote-job-search needs LinkedIn coverage. Never logs in, scrapes, or bypasses CAPTCHA.
---

# LinkedIn Job Search (permitted access only)

LinkedIn has no public job-search API for individuals, and its terms forbid automated scraping.
So this skill works **only** with:

1. **Public web search results** (WebSearch with `site:linkedin.com/jobs/view` queries).
2. **LinkedIn job-alert emails**, if a Gmail connector is available in this session (search
   `from:jobalerts-noreply@linkedin.com newer_than:3d`), reading only subjects/snippets and job URLs.
3. **Links or text the user pastes** from their own logged-in browser.

Never: log in with credentials, use cookies, call `linkedin.com/voyager` or `jobs-guest` endpoints,
run Playwright/Selenium against LinkedIn, solve CAPTCHAs, or auto-apply ("Easy Apply" bots).
(Researched and rejected repos that do this: see docs/GITHUB_RESEARCH.md.)

## Find jobs

1. Get queries: `python3 scripts/jobs.py queries linkedin`.
   Run at most 3 of them (shared budget of 6 searches per daily run). Add "past week" style terms if useful.
2. From results keep only `linkedin.com/jobs/view/<id>` URLs. Skip ones `python3 scripts/jobs.py seen <url>` reports as seen.
3. Read the snippet for title, company, location, posted date. Do NOT WebFetch LinkedIn pages
   (they require login and the fetch will fail or be blocked). If the snippet lacks location, search the
   same title + company on the company careers page or an ATS (Greenhouse/Lever/Ashby). That often
   gives the canonical, verifiable URL and the full JD. Prefer that URL as `url`, keep the LinkedIn one in `description`.
4. Add them in one batch: `python3 scripts/jobs.py add --source linkedin <<'JSON'` + JSON list + `JSON` (heredoc on stdin; avoids quote problems).

## Location restrictions

Treat as **restricted**: "United States", "US only", "EU/EEA", "UK", "Canada", "LATAM", "Vietnam", "Egypt",
any single country other than Pakistan, unless the post also says worldwide/anywhere/APAC/EMEA/Pakistan.
LinkedIn's "Remote" label alone means **unclear**, not eligible: say so instead of guessing.

## Recruiters & hiring managers (on request, for shortlisted jobs only)

- WebSearch: `site:linkedin.com/in "<Company>" (recruiter OR "talent acquisition" OR "engineering manager")`.
- Report name, title, profile URL **as shown in the search result**. Never guess emails or invent people.
- Save useful contacts as a note: `python3 scripts/jobs.py status shortlisted <id> --note "Recruiter: Name (url)"`.
- Outreach drafts come from `application-assistant`. Nothing is sent without the user's explicit approval.

## Optional: profile improvement

For headline/About rewrites aimed at recruiters, the MIT-licensed `linkedin-profile-optimizer` skill
from sergebulaev/linkedin-skills can be installed separately (see docs/GITHUB_RESEARCH.md). Use goal "job seeking".
