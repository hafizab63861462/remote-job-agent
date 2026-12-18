"""Transparent, deterministic match scoring (0-100).

Component          max  how
-----------------  ---  ---------------------------------------------------------
technical_skills    35  weighted profile skills found in title+JD, primary-stack
                        bonus, penalty when the role's main stack is not yours
experience          10  years required vs your years (unknown = neutral 7)
seniority           10  senior/lead = 10, mid = 8, staff/principal = 5, junior/manager = 2
remote_eligibility  20  eligible (remote PK / Lahore on-site) 20, likely 14, relocation 12,
                        unclear 8 (restricted / on-site outside Lahore -> excluded)
salary              10  >= floor 10, straddles 8, unknown 5, below 0 (flagged). Floors:
                        remote USD 1,200/mo, local PKR 200k/mo, hourly USD 10/hr;
                        Punjab government jobs exempt
employment_type      5  full-time/contract/part-time/freelance 5, unknown 4, internship 0
title_relevance      5  priority title 5, secondary (QA/SDET, data) 3
domain_interest      5  FinTech / Healthcare / Trading / Gaming / AI mentioned

Technical gate: technical_skills < 10 caps the total at 40, < 18 caps it at 60,
so a matching title / worldwide location cannot carry a job whose stack is not yours.
"""
import hashlib
import re

FX_TO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "CAD": 0.73, "AUD": 0.66, "AED": 0.272, "SAR": 0.267, "PKR": 1 / 280.0}
_CUR = r"\$|usd|us\$|€|eur|£|gbp|pkr|rs\.?|aed|sar"
_CUR_MAP = {"$": "USD", "usd": "USD", "us$": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP",
            "pkr": "PKR", "rs": "PKR", "rs.": "PKR", "aed": "AED", "sar": "SAR"}


def _has(text, phrase):
    """Whole-word-ish phrase match (handles dots, slashes, plus signs)."""
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text) is not None


# ------------------------------------------------------------------ identity / dedupe

_CO_SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|gmbh|corp|corporation|co|plc|s\.?a\.?|b\.?v\.?|technologies|labs)\b\.?", re.I)


def norm_company(name):
    s = _CO_SUFFIX.sub("", (name or "").lower())
    return re.sub(r"[^a-z0-9]+", "", s)


def norm_title(title):
    s = (title or "").lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"\b(remote|worldwide|anywhere|global|100%|full[- ]?time|contract|wfh|hiring|urgent)\b", " ", s)
    s = s.replace("sr.", "senior").replace("sr ", "senior ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def job_key(job):
    base = norm_company(job.get("company")) + "|" + norm_title(job.get("title"))
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------------ filters

def title_allowed(title, search):
    t = " %s " % (title or "").lower()
    if any(x in t for x in search["title_exclude"]):
        return False
    return any(x in t for x in search["title_include"])


def _relocation_offered(desc, rules):
    if any(n in desc for n in rules.get("relocation_negations", [])):
        return False
    return any(p in desc for p in rules.get("relocation_phrases", []))


def classify_location(job, search):
    """Returns (eligibility, reason).

    eligibility: eligible | likely | relocation | unclear | restricted | not_remote
    Priority (profile): remote open to Pakistan > Lahore on-site/hybrid > other PK cities remote-only
    > international remote accepting Pakistan > relocation roles.
    """
    rules = search["location_rules"]
    loc = (job.get("location") or "").lower().strip()
    desc = (job.get("description") or "").lower()
    title = (job.get("title") or "").lower()
    onsite = job.get("remote") is False or re.search(r"\b(on-?site|hybrid|in-office|office-based)\b", title + " " + loc)
    remote_loc = re.search(r"\bremote\b", loc) or job.get("remote") is True
    home = rules.get("home_city", "lahore")
    pk_city = next((c for c in rules.get("pakistan_cities", []) if _has(loc, c)), None)
    if pk_city or _has(loc, "pakistan"):
        if _has(loc, home):
            return "eligible", "Lahore (%s)" % ("remote" if remote_loc and not onsite else "on-site/hybrid OK")
        if pk_city and onsite and not remote_loc:
            return "not_remote", "on-site in %s (outside Lahore: remote only)" % pk_city.title()
        return "eligible", "Pakistan: %s" % (job.get("location") or "")[:40]

    # country in the title ("Senior Engineer (Argentina)") overrides a generic "Anywhere" label
    for place in rules["restricted_places"]:
        if len(place) > 3 and _has(title, place) and not _has(title, "pakistan"):
            elig, reason = "restricted", "title names %s" % place.title()
            break
    else:
        elig, reason = _classify_remote(job, search)
    # relocation roles (priority 5): only when the limit is the place, not a citizenship/clearance rule
    if (elig == "not_remote" or reason.startswith("location limited")) and _relocation_offered(desc, rules):
        return "relocation", "%s, but offers relocation/visa" % reason
    return elig, reason


def _classify_remote(job, search):
    """Remote-eligibility for non-Pakistan locations."""
    rules = search["location_rules"]
    loc = (job.get("location") or "").lower().strip()
    desc = (job.get("description") or "").lower()
    title = (job.get("title") or "").lower()
    blob = " ".join([title, loc, desc])

    if job.get("remote") is False or re.search(r"\b(on-?site only|hybrid|in-office|in office \d)\b", title + " " + loc):
        if not re.search(r"\bremote\b", loc):
            return "not_remote", "hybrid/on-site"

    for p in rules["restricted_phrases"]:
        if _has(blob, p):
            # an explicit "worldwide"/"pakistan" in the location field wins outright
            if any(_has(loc, e) for e in ("worldwide", "anywhere", "pakistan", "global")):
                break
            # "US-based company, hiring anywhere" -> conflicting signals, let a human/Claude check
            if not _has(loc, p) and any(g in desc for g in ("work from anywhere", "anywhere in the world", "hire globally", "hiring globally", "pakistan")):
                return "unclear", "conflicting: '%s' but JD also says global" % p
            return "restricted", "says '%s'" % p

    if any(_has(loc, e) for e in rules["eligible"]):
        # aggregators often label country-specific jobs "Anywhere": look for tell-tale JD hints
        for hint in rules.get("country_hints", []):
            if hint in desc and "pakistan" not in desc:
                return "unclear", "says '%s' but JD hints '%s'" % ((job.get("location") or "")[:25], hint)
        return "eligible", "location: %s" % (job.get("location") or "")[:40]
    if re.search(r"\bpakistan\b", desc):
        return "eligible", "JD mentions Pakistan"

    tokens = [t.strip() for t in re.split(r"[,/|;()+&]|\bor\b|\band\b", loc) if t.strip()]
    tokens = [t for t in tokens if t not in ("remote", "remote-first", "fully remote", "100% remote", "")]
    places = [t for t in tokens if not t.startswith("utc") and not t.startswith("gmt")]
    likely_hit = any(_has(loc, e) for e in rules["likely"])
    restricted_places = set(rules["restricted_places"])
    if places and not likely_hit:
        named = [t for t in places if t in restricted_places or any(_has(t, r) for r in restricted_places if len(r) > 3)]
        if named and len(named) == len(places):
            if any(p in desc for p in ("work from anywhere", "anywhere in the world", "hire globally", "hiring globally")):
                return "likely", "location lists %s but JD says anywhere" % named[0]
            return "restricted", "location limited to %s" % ", ".join(named[:3])
    if likely_hit:
        return "likely", "location: %s" % (job.get("location") or "")[:40]
    for e in ("work from anywhere", "anywhere in the world", "hire globally", "hiring globally", "fully distributed", "any timezone"):
        if e in desc:
            return "likely", "JD: '%s'" % e
    if not places:
        return "unclear", "says only 'Remote'"
    return "unclear", "location '%s' not recognised" % (job.get("location") or "")[:40]


# ------------------------------------------------------------------ salary

_SAL_RE = re.compile(
    r"(?<![a-z])(?P<cur>" + _CUR + r")\s?(?P<a>\d{1,3}(?:[,\.]\d{3})+|\d+(?:\.\d+)?)\s?(?P<ak>k)?"
    r"(?:\s?(?:-|–|—|to)\s?(?:" + _CUR + r")?\s?(?P<b>\d{1,3}(?:[,\.]\d{3})+|\d+(?:\.\d+)?)\s?(?P<bk>k)?)?"
    r"(?P<tail>[^.\n]{0,25})",
    re.I,
)


def _to_num(s, k):
    s = s.replace(",", "")
    if re.match(r"^\d{1,3}\.\d{3}$", s):  # 120.000 European thousands
        s = s.replace(".", "")
    n = float(s)
    return n * 1000 if k else n


def parse_salary_text(text):
    """Find a salary in free text. Returns (min_month_usd, max_month_usd, note) or (None, None, '')."""
    if not text:
        return None, None, ""
    for m in _SAL_RE.finditer(text):
        tail = (m.group("tail") or "").lower()
        if re.match(r"\s?(m\b|mm\b|million|billion|bn\b)", tail):
            continue
        cur = _CUR_MAP[m.group("cur").lower()]
        a = _to_num(m.group("a"), m.group("ak"))
        b = _to_num(m.group("b"), m.group("bk")) if m.group("b") else a
        if m.group("b") and m.group("bk") and not m.group("ak") and a < 1000:
            a *= 1000  # "$80-100k"
        lo, hi = min(a, b), max(a, b)
        if hi < 5:
            continue
        if cur == "PKR":
            mult, period = (1.0, "monthly") if hi < 1500000 else (1 / 12.0, "yearly")
        elif re.search(r"(hour|hr\b|/h\b|hourly)", tail) or hi < 300:
            mult, period = 160.0, "hourly"
        elif re.search(r"(month|/mo|monthly|pm\b)", tail) or hi < 20000:
            mult, period = 1.0, "monthly"
        else:
            mult, period = 1 / 12.0, "yearly"
        fx = FX_TO_USD.get(cur, 1.0)
        note = "%s %s" % (cur, period) + ("" if cur == "USD" else " (approx FX)")
        return round(lo * mult * fx), round(hi * mult * fx), note
    return None, None, ""


def salary_month(job):
    """Returns (min_month, max_month, note)."""
    smin, smax = job.get("salary_min"), job.get("salary_max")
    if smin or smax:
        smin = smin or smax
        smax = smax or smin
        if smax < 300:  # hourly rate
            return round(smin * 160), round(smax * 160), "USD hourly x160 (source field)"
        if smax < 20000:  # boards sometimes send monthly numbers
            return round(smin), round(smax), "USD (source field)"
        return round(smin / 12), round(smax / 12), "USD yearly (source field)"
    for text in (job.get("salary_text"), (job.get("description") or "")[:4000]):
        lo, hi, note = parse_salary_text(text or "")
        if lo:
            return lo, hi, note
    return None, None, ""


# ------------------------------------------------------------------ scoring

def _years_required(text):
    vals = []
    for m in re.finditer(r"(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(?:\d{1,2})?\s*\+?\s*(?:years|yrs|year)", text):
        n = int(m.group(1))
        if 1 <= n <= 15:
            vals.append(n)
    return max(vals) if vals else None


def score_job(job, profile, search):
    """Returns dict with score, breakdown, matched, missing, flags, eligibility. Never mutates job."""
    title = (job.get("title") or "").lower()
    desc = (job.get("description") or "").lower()
    tags = " ".join(job.get("tags") or [])
    text = " ".join([title, tags, desc])
    head = " ".join([title, tags, desc[:800]])
    flags = []
    bd = {}

    # technical skills (35)
    matched, mweight = [], 0
    for s in profile["skills"]:
        if any(_has(text, a) for a in s["aliases"]):
            matched.append(s["name"])
            mweight += s["weight"]
    coverage = min(mweight / 14.0, 1.0) * 25
    # primary-stack bonus needs real stack words, not just "full stack" in the title
    primary = 10 if re.search(r"node|react|next\.?js|typescript|javascript|nestjs|\bmern\b|\bmean stack\b", head) else 0
    missing, penalty = [], 0
    for f in profile["non_matching_stack"]:
        if _has(title, f):
            missing.append(f)
            penalty += 15
        elif len(re.findall(r"(?<![a-z0-9])" + re.escape(f) + r"(?![a-z0-9])", desc)) >= 2:
            missing.append(f)
            penalty += 4
    for f in profile.get("adjacent_skills", []):
        if _has(title, f) or len(re.findall(r"(?<![a-z0-9])" + re.escape(f) + r"(?![a-z0-9])", desc)) >= 2:
            missing.append(f + " (adjacent)")
            penalty += 2 if not _has(title, f) else 5
    bd["technical_skills"] = max(0, round(min(coverage + primary, 35) - min(penalty, 25)))

    # experience (10)
    yrs = _years_required(desc)
    mine = profile["years_experience"]
    if yrs is None:
        bd["experience"] = 7
    elif yrs <= mine:
        bd["experience"] = 10
    elif yrs == mine + 1:
        bd["experience"] = 8
    elif yrs == mine + 2:
        bd["experience"] = 5
    else:
        bd["experience"] = 2
        flags.append("asks %s+ yrs" % yrs)

    # seniority (10)
    if re.search(r"\b(intern|junior|jr\.?|graduate|entry[- ]level|trainee)\b", title):
        bd["seniority"] = 2
    elif re.search(r"\b(director|vp|head of|manager|cto)\b", title) and "engineering manager" not in title:
        bd["seniority"] = 2
    elif re.search(r"\b(staff|principal|distinguished|architect)\b", title):
        bd["seniority"] = 5
    elif re.search(r"\b(senior|sr\.?|lead|tech lead|technical lead)\b", title):
        bd["seniority"] = 10
    else:
        bd["seniority"] = 8

    # remote eligibility (20)
    elig, reason = classify_location(job, search)
    bd["remote_eligibility"] = {"eligible": 20, "likely": 14, "relocation": 12, "unclear": 8}.get(elig, 0)
    for w in search["location_rules"].get("timezone_warnings", []):
        if w in desc:
            flags.append("timezone: '%s'" % w)
            bd["remote_eligibility"] = max(0, bd["remote_eligibility"] - 4)
            break

    # salary (10)
    smin, smax, snote = salary_month(job)
    sal = profile["salary"]
    local = elig == "eligible" and (reason.startswith("Lahore") or reason.startswith("Pakistan")) or "PKR" in snote
    floor = sal["min_pkr_month_local"] / float(sal["pkr_per_usd"]) if local else sal["min_usd_month_remote"]
    floor_txt = "PKR %s/mo" % format(sal["min_pkr_month_local"], ",") if local else "USD %s/mo" % sal["min_usd_month_remote"]
    if any(k in text for k in sal.get("exempt_keywords", [])):
        bd["salary"] = 10  # Punjab government: apply regardless of salary
        flags.append("Punjab govt job (salary rule exempt)")
    elif smax is None:
        bd["salary"] = 5
    elif "hourly" in snote and smax / 160.0 < sal["min_usd_hour"]:
        bd["salary"] = 0
        flags.append("hourly below USD %s/hr" % sal["min_usd_hour"])
    elif smin >= floor:
        bd["salary"] = 10
    elif smax >= floor:
        bd["salary"] = 8
    else:
        bd["salary"] = 0
        flags.append("salary below %s" % floor_txt)

    # employment type (5)
    et = " ".join([job.get("employment_type") or "", title, desc[:1500]])
    if re.search(r"\bintern(ship)?\b", et):
        bd["employment_type"] = 0
    elif re.search(r"full[- ]?time|permanent|contract|contractor|freelance|b2b", job.get("employment_type") or ""):
        bd["employment_type"] = 5
    elif re.search(r"full[- ]?time|part[- ]?time|contract|freelance|hourly", et):  # all accepted
        bd["employment_type"] = 5
    else:
        bd["employment_type"] = 4

    # title relevance (5)
    fams = [r"full[- ]?stack", r"node", r"back[- ]?end", r"react|next\.?js|front[- ]?end", r"\bai\b|llm|automation",
            r"tech(nical)? lead|lead (developer|engineer)", r"software (engineer|developer)|javascript|typescript"]
    fams += [r"\bmern\b|\bmean\b", r"team lead", r"\bmcp\b|agent"]
    secondary = [r"\bqa\b|sdet|test automation|quality assurance|automation test", r"data (analyst|scientist)"]
    if any(re.search(f, title) for f in fams):
        bd["title_relevance"] = 5
    elif any(re.search(f, title) for f in secondary):
        bd["title_relevance"] = 3  # secondary targets
    else:
        bd["title_relevance"] = 2 if re.search(r"engineer|developer", title) else 0

    # domain interest (5)
    bd["domain_interest"] = 5 if any(_has(text, d) for d in profile.get("domain_keywords", [])) else 0

    total = sum(bd.values())
    # technical gate: remote/salary/title points cannot carry a job whose stack is not yours
    if bd["technical_skills"] < 10:
        total = min(total, 40)
        flags.append("weak stack match (capped at 40)")
    elif bd["technical_skills"] < 18:
        total = min(total, 60)
    if elig in ("restricted", "not_remote"):
        total = 0
    return {
        "score": int(total),
        "breakdown": bd,
        "eligibility": elig,
        "eligibility_reason": reason,
        "matched": matched,
        "missing": missing,
        "flags": flags,
        "salary_month_min": smin,
        "salary_month_max": smax,
        "salary_note": snote,
        "years_required": yrs,
    }
