"""ATS keyword coverage: which job keywords a tailored resume contains.

Deterministic and offline. It only measures keyword coverage (what most ATS
filters rank on); it never suggests adding a skill the profile says you lack.
"""
import re

from .scoring import _has
from .util import clean_text

# general terms recruiters' ATS filters often look for (in addition to profile skills)
GENERAL_TERMS = [
    "agile", "scrum", "jira", "system design", "architecture", "scalable", "scalability", "performance", "security",
    "code review", "mentoring", "leadership", "stakeholders", "cross-functional", "ownership", "saas", "b2b", "api",
    "unit tests", "integration tests", "documentation", "production support", "on-call", "monitoring", "observability",
    "cloud", "serverless", "lambda", "ec2", "s3", "data modeling", "migrations", "refactoring", "debugging", "html", "css",
    "sql", "nosql", "git", "linux", "devops", "a/b testing", "analytics", "communication",
]


def ats_report(jd_text, resume_text, profile, target=90):
    jd = " %s " % clean_text(jd_text).lower()
    cv = " %s " % clean_text(resume_text).lower()
    have, missing_ok, missing_no = [], [], []

    for s in profile["skills"]:
        hits = [a for a in s["aliases"] if _has(jd, a)]
        if not hits:
            continue
        label = hits[0]
        if any(_has(cv, a) for a in hits):
            have.append(label)
        else:
            missing_ok.append(label)  # you have this skill: add it truthfully where it fits
    known = {a for s in profile["skills"] for a in s["aliases"]}
    for t in GENERAL_TERMS:
        if t in known or not _has(jd, t):
            continue
        (have if _has(cv, t) else missing_ok).append(t)
    for t in sorted(set(profile.get("non_matching_stack", []) + profile.get("no_experience", []))):
        term = re.sub(r"\s*\(.*\)", "", t)
        if _has(jd, term) and not _has(cv, term):
            missing_no.append(term)

    total = len(have) + len(missing_ok)
    score = round(100.0 * len(have) / total) if total else 100
    lines = ["ATS keyword coverage: %d%% (%d/%d) - target %d%%: %s" % (score, len(have), total, target, "PASS" if score >= target else "BELOW TARGET")]
    if missing_ok:
        lines.append("Add if truthful (in your profile): " + ", ".join(missing_ok))
    if missing_no:
        lines.append("JD asks, you have NO experience - do not add; answer honestly: " + ", ".join(missing_no))
    lines.append("Matched: " + (", ".join(have) or "-"))
    return "\n".join(lines)
