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

## 4. Form answers
Use the table in `config/me.md`. Salary: PKR 330,000/month (negotiable) local, USD 2,000/month (negotiable) remote,
or the posted range if lower; contract USD 15-20/hr. Skills on the do-not-claim list → "No experience". OK to tick
"I agree to the terms & privacy policy". Intro video / unknown fields → ask.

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
