"""Shared constants and helpers (paths, titles, polite HTTP with cache)."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"              # HTTP cache and build files, never pushed
SOURCES = DATA / "sources"      # the 7 messy source files + reference tables (what Power BI reads)
REF = SOURCES / "reference"
OUT = DATA / "output"           # SQL results (reference values, KPI tables)
SITE = ROOT / "site"

TITLE = "One version of the truth for content operations"
SUBTITLE = "A maintainable Power BI model built from messy Excel, SharePoint and platform exports"
COMPANY = "a fictional global retailer's in-house content operations team"
REPO = "powerbi-service-levels-capacity-case-study"
PAGES_URL = f"https://albt-france.github.io/{REPO}"
PDF_NAME = "content-ops-powerbi-case-study.pdf"
USER_AGENT = "powerbi-ops-case-study/1.0"
FOOT = "Independent case study · fictional company and simulated data · not affiliated with any employer or client"
# the AI note is written once, in README.md (section "AI note"); the PDF reads it from there
AI = next(line.strip() for line in (ROOT / "README.md").read_text(encoding="utf-8").splitlines() if line.startswith("AI-assisted workflow:"))

HUBS = ["AMS", "LON", "BCN", "NYC"]
TEAMS = ["Design", "Copy", "Video", "Localisation", "QA"]
START, END, SNAPSHOT = "2025-01-01", "2026-12-31", "2026-11-27"   # data cut-off = SNAPSHOT

_last: dict[str, float] = {}


def polite_get(url: str, delay: float = 1.0) -> bytes:
    """GET with a neutral User-Agent, at most 1 request per second per host, disk cache in data/raw/http/.
    No retry on 403/429: blocked means stop."""
    import requests  # noqa: PLC0415
    from urllib.parse import urlparse  # noqa: PLC0415

    path = RAW / "http" / hashlib.sha1(url.encode()).hexdigest()[:16]
    if path.exists():
        return path.read_bytes()
    host = urlparse(url).netloc
    wait = delay - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
    _last[host] = time.time()
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code} for {url}: blocked or missing, not retried")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return r.content


def save_json(name: str, obj) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
