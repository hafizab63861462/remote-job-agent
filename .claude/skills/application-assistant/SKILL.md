---
name: application-assistant
description: Prepare and (with approval) submit applications: tailored ATS resume (90+ keyword score) and cover letter as PDFs, form answers, recruiter replies, follow-ups, and the application tracker. Use when the user says "apply to #id", "prepare application for #id", "cover letter for #id", "reply to this recruiter", "fill this form", "what follow-ups are due", or "show my applications".
---

# Application Assistant

## Inputs (load only these)
1. `python3 scripts/jobs.py show <id> --full`
2. `config/me.md`: facts, form answers, salary answers, rules. The only source of facts about the user.
3. `config/master_resume.md`: master resume (read-only; **never edit or overwrite it**).
4. Company notes: `python3 scripts/jobs.py company show "<Company>"` (if any).

Unknown fact or question not answered in `config/me.md` → ask the user, never invent. Don't re-ask anything answered there.

## 1. Pre-checks (stop if any fails)
- Already applied? `jobs.py status applied` refuses duplicates; also `jobs.py seen <url>`. Never re-apply with another email.
- Asks for payment/fees, or the site looks unverified (see `company-research`)? Stop and warn.
- Salary below floor (remote USD 1,200/mo, local PKR 200,000/mo, hourly USD 10, fixed USD 100)? Flag it and ask,
  except Punjab government jobs (apply regardless).

## 2. Tailored resume (per job)
1. `python3 scripts/jobs.py appdir <id>` → `applications/<id>-<slug>/`.
2. Write `resume.html` from `templates/resume_template.html`, using only master-resume facts. Reorder and reword
   to mirror the JD's keywords; put the most relevant current-role bullets first. Single column, no tables or images.
3. Check: `python3 scripts/jobs.py ats <id> applications/<id>-<slug>/resume.html`. Target ≥ 90.
   - "Add if truthful": add where it is genuinely true per `config/me.md`.
   - "NO experience" terms: never add. If still < 90 only because of those, say so and stop there.
4. `bash scripts/to_pdf.sh applications/<id>-<slug>/resume.html Hafiz_Abdullah_Resume.pdf`

## 3. Cover letter
`cover_letter.html` from `templates/cover_letter_template.html` → `Hafiz_Abdullah_Cover_Letter.pdf` (same script).
≤ 220 words, specific to the company and role. **Must say the user currently works at their current employer (name and title from `config/me.md`),
that the contract ends soon, and that they are available immediately.** Never mention a layoff. Mention full US-hours overlap when relevant.
Plain voice: no "passionate", "rockstar", "synergy".

1. **Why I'm a match**: 3-5 bullets mapping JD requirements to CV evidence.
2. **Gaps & how to address them**: honest; suggest framing (adjacent experience, quick upskill), never fake.
3. **Application message** (≤120 words): for form "Why are you interested?" fields.
4. **Cover letter** (≤220 words): specific to the company/product, mentions immediate availability,
   remote from Pakistan (UTC+5) and overlap hours they need.
5. **CV tweaks**: 3-6 concrete edits (reorder skills, surface a relevant project, mirror JD keywords truthfully).
6. **Recruiter / hiring-manager outreach**: LinkedIn connection note (≤300 chars) and a short follow-up (≤90 words).
7. **Screening answers**: use the confirmed answers below; work authorization (remote contractor or via EOR;
   no visa sponsorship needed).

## Confirmed screening answers (user, 2026-12-18; never state lower figures)

- Current company: Walee (Associate Senior Team Lead, 07/2025 - Present).
- Current salary: PKR 330,000 per month.
- Notice period: Immediately. Reason if asked: current Walee contract is ending.
- Expected salary, PKR-paid jobs: PKR 250,000 per month (will accept offers around this).
- Expected salary, USD/foreign-currency jobs: USD 1,800-2,000 per month.
- Hourly contract rate: USD 20/hr (user's deliberate choice, even when the posted range is higher).
- No paid Microsoft 365 subscription; has used Claude Cowork.
- Master resume: ~/Downloads/Abdullah_Resume.pdf (Dec 16, 2026). Tailored resumes: applications/_build/build_resumes.py.

## 5. Submit (only with approval)
- Show a short summary first: job, resume + cover letter files, key answers, salary written. Submit only after
  the user approves (or under standing approval for a named batch).
- Use a browser tool connected to the user's own browser if available; otherwise hand the files and answers to the user.
- CAPTCHA, login, or payment step → stop and hand over.
- **After** a confirmation page/email:
  `python3 scripts/jobs.py status applied <id> --resume "applications/<id>-<slug>/Hafiz_Abdullah_Resume.pdf" --salary "<as written>" --via "<channel>"`
  (sets date and a follow-up in 7 days). No confirmation → don't mark Applied; say so.

## 6. Recruiter replies & outreach
- Reply: 3-5 sentences, short background (from `config/me.md`: years, current role, payments + AI/MCP), interest
  in the role, availability, and attach `Hafiz_Abdullah_Resume.pdf`. Show the draft; send only after approval.
- Never guess recruiter emails. LinkedIn messages: see `linkedin-job-search` (one at a time, confirm the thread).

## 7. Tracking
- Sheet: `python3 scripts/jobs.py sheet` → `reports/applications_tracker.csv` (company, role, link, date, status,
  salary, resume used, follow-up date). Opens in Excel/Numbers/Google Sheets.
- Due follow-ups: `python3 scripts/jobs.py followups`. Status changes: `jobs.py status interview|offer|rejected <id> --note ...`.
- Offers: never accept or agree to a salary. Summarise and ask the user.

Keep chat replies short: list files created, ATS score, anything needing the user's answer.
