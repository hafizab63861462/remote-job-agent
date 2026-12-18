---
name: application-assistant
description: Prepare application material for a chosen job: fit summary, skill gaps, tailored application message, short cover letter, CV tweaks and recruiter outreach drafts. Use when the user says "prepare application for #id", "write a cover letter for #id", "draft recruiter message", "tailor my CV". Drafts only. Never submits or sends anything without explicit approval.
---

# Application Assistant

## Inputs (load only these)

1. `python3 scripts/jobs.py show <id> --full` (job, score, gaps).
2. `config/cv.md` (the user's real experience; the only source of facts about them).
3. Company notes if any: `python3 scripts/jobs.py company show "<Company>"`.

If `config/cv.md` still has `TODO` placeholders where a fact is needed, ask the user for that fact
rather than inventing it. Never invent employers, dates, metrics, degrees or skills.

## Output

Create the folder: `python3 scripts/jobs.py appdir <id>` → prints `applications/<id>-<slug>/`.
Write ONE file there, `drafts.md`, with these sections:

1. **Why I'm a match**: 3-5 bullets mapping JD requirements to CV evidence.
2. **Gaps & how to address them**: honest; suggest framing (adjacent experience, quick upskill), never fake.
3. **Application message** (≤120 words): for form "Why are you interested?" fields.
4. **Cover letter** (≤220 words): specific to the company/product, mentions immediate availability,
   remote from Pakistan (UTC+5) and overlap hours they need.
5. **CV tweaks**: 3-6 concrete edits (reorder skills, surface a relevant project, mirror JD keywords truthfully).
6. **Recruiter / hiring-manager outreach**: LinkedIn connection note (≤300 chars) and a short follow-up (≤90 words).
7. **Screening answers**: salary expectation (from profile minimum upward, in USD/month), notice period
   ("immediately"), work authorization (remote contractor or via EOR; no visa sponsorship needed).

Voice: plain, specific, no buzzwords ("passionate", "synergy", "rockstar"), no em-dash overuse, no invented
enthusiasm about things the JD doesn't say. Keep the user's voice. Mirror any tone they've approved before.

## After drafting

- Show the user only the application message and cover letter in chat; the rest is in the file.
- Ask: "Mark #id as shortlisted?" and, after they say they applied, run
  `python3 scripts/jobs.py status applied <id> --note "<date> via <channel>"`.
- **Never** submit a form, send an email/LinkedIn message or connection request yourself. If the user asks
  you to send it, confirm the exact text and recipient first, and only use tools they've connected.
