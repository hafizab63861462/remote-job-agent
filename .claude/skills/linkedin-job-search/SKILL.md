---
name: linkedin-job-search
description: LinkedIn jobs, recruiters, Easy Apply and LinkedIn messages for the user. Use when the user asks for LinkedIn jobs, recruiters or hiring managers, to Easy Apply to a job, or to message someone on LinkedIn, or when remote-job-search needs LinkedIn coverage. Finds jobs through public search results, job-alert emails and pasted links; acts on LinkedIn only in the user's own browser, one item at a time, with approval. Never scrapes, logs in for the user or bypasses CAPTCHA.
---

# LinkedIn

## Find jobs (no browser needed)
1. Queries: `python3 scripts/jobs.py queries linkedin` (counts toward the run's search budget).
2. Keep `linkedin.com/jobs/view/<id>` results; skip ones `jobs.py seen <url>` reports as seen.
3. Use the snippet for title, company, location, date. Don't WebFetch LinkedIn (it needs login). If location or
   eligibility is missing, look for the same role on the company careers page/ATS and prefer that URL.
4. LinkedIn job-alert emails, if a Gmail connector is available: `from:jobalerts-noreply@linkedin.com newer_than:3d`, read subjects/snippets and job URLs only.
5. Add in one batch: `python3 scripts/jobs.py add --source linkedin <<'JSON'` + JSON list + `JSON`.

Eligibility: "Remote" alone = unclear. Restricted to one country other than Pakistan = excluded, unless the
post offers relocation/visa (then it's priority 5). Lahore on-site/hybrid = eligible.

## Easy Apply (only when the user asks, in their own logged-in browser)
Requires a browser tool connected to the user's own Chrome (e.g. Claude in Chrome). Without one, give the user
the prepared answers and resume from `application-assistant` to paste themselves.
1. Prepare first with `application-assistant` (tailored resume PDF, answers from `config/me.md`).
2. One job at a time. Fill fields only from `config/me.md`; unknown question → stop and ask the user.
3. Upload `Hafiz_Abdullah_Resume.pdf` from that job's `applications/` folder.
4. Before the final Submit: show the user a summary (job, answers given, salary written, resume file) and
   wait for approval, unless they gave standing approval for this named batch.
5. After submitting, confirm LinkedIn shows "Application sent"/"Applied", then
   `python3 scripts/jobs.py status applied <id> --via "LinkedIn Easy Apply" --resume "<path>" --salary "<as written>"`.
6. CAPTCHA, security check, login prompt, or anything asking for payment → stop and hand over to the user.
Pace it like a person (no rapid batches): heavy automation can get a LinkedIn account restricted.

## Recruiters & hiring managers (shortlisted jobs only)
- WebSearch `site:linkedin.com/in "<Company>" (recruiter OR "talent acquisition" OR "engineering manager")`.
- Report name, title, profile URL as shown in results. Never guess emails, never invent people.
- Save: `python3 scripts/jobs.py status shortlisted <id> --note "Recruiter: Name (url)"`.

## Messages (drafts from application-assistant)
- One message at a time. Open the thread, **confirm the name and headline match the intended person**,
  then show the user the exact text and send only after approval.
- Recruiter replies: short background summary + attach the resume (see `application-assistant`).
- Log it: `python3 scripts/jobs.py status <current status> <id> --note "Messaged <name> <date>"`.

## Optional
To polish the LinkedIn profile, the MIT-licensed `linkedin-profile-optimizer` from sergebulaev/linkedin-skills
(goal "job seeking") can be installed separately; see docs/GITHUB_RESEARCH.md.
