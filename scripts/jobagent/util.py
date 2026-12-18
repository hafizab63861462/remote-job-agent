"""Shared helpers: paths, config, text cleanup, dates, HTTP. Stdlib only (Python 3.9+)."""
import gzip
import html
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"
APPS_DIR = ROOT / "applications"
DB_PATH = DATA_DIR / "jobs.db"


def load_json(name):
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def load_config():
    return load_json("profile.json"), load_json("search.json")


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_text(value, limit=None):
    """HTML -> plain text, collapsed whitespace."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    text = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h\d)\s*/?>", " \n", value)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(html.unescape(text))
    text = _WS_RE.sub(" ", text).strip()
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + " ..."
    return text


def now_utc():
    return datetime.now(timezone.utc)


def parse_date(value):
    """Accept epoch seconds/ms, ISO-8601 or RFC-822. Returns aware datetime or None."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
            num = float(value)
            if num > 1e12:
                num /= 1000.0
            return datetime.fromtimestamp(num, tz=timezone.utc)
        s = str(value).strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            try:
                dt = parsedate_to_datetime(s)
            except (TypeError, ValueError):
                m = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})", s)
                if not m:
                    m2 = re.match(r"(\d{4}-\d{2}-\d{2})", s)
                    if not m2:
                        return None
                    dt = datetime.fromisoformat(m2.group(1))
                else:
                    dt = datetime.fromisoformat(m.group(1) + "T" + m.group(2))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def age_hours(dt):
    if dt is None:
        return None
    return max(0.0, (now_utc() - dt).total_seconds() / 3600.0)


_TRACKING_PARAMS = re.compile(r"^(utm_|ref$|refs$|source$|src$|gh_src$|lever-source|trk|trackingid|ref_id|referrer)", re.I)


def canonical_url(url):
    if not url:
        return ""
    try:
        p = urllib.parse.urlsplit(url.strip())
        q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not _TRACKING_PARAMS.match(k)]
        path = p.path.rstrip("/") or "/"
        return urllib.parse.urlunsplit((p.scheme.lower() or "https", p.netloc.lower(), path, urllib.parse.urlencode(q), ""))
    except ValueError:
        return url.strip()


def _ssl_context():
    ctx = ssl.create_default_context()
    try:  # python.org macOS builds may lack root certs; certifi fixes it if installed
        import certifi  # type: ignore
        ctx.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return ctx


_CTX = None


def http_get(url, timeout=20, user_agent="remote-job-agent/1.0", method="GET", max_bytes=8_000_000, headers=None):
    """Returns (status, text). status 0 = network error (text holds the error)."""
    global _CTX
    if _CTX is None:
        _CTX = _ssl_context()
    hdrs = {"User-Agent": user_agent, "Accept": "application/json, application/rss+xml, text/html;q=0.8, */*;q=0.5", "Accept-Encoding": "gzip"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as resp:
            raw = resp.read(max_bytes) if method != "HEAD" else b""
            if resp.headers.get("Content-Encoding") == "gzip" and raw:
                raw = gzip.decompress(raw)
            return resp.status, raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except ssl.SSLCertVerificationError as e:
        return 0, "SSL certificate error (on macOS run: /Applications/Python*/Install\\ Certificates.command, or pip3 install certifi): %s" % e
    except Exception as e:  # noqa: BLE001 - network errors of all kinds are reported, not raised
        return 0, "%s: %s" % (type(e).__name__, e)
