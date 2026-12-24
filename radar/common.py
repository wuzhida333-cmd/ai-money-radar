"""Shared helpers for the AI Money Radar collectors."""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INBOX_DIR = DATA_DIR / "inbox"
CONFIG_DIR = Path(__file__).resolve().parent / "config"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
CST = timezone(timedelta(hours=8))

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "spm_id_from", "vd_source", "share_source", "share_medium", "share_plat",
    "share_session_id", "share_tag", "share_times", "timestamp", "unique_k",
    "from_spmid", "is_story_h5", "mid", "msource", "bbid", "ts", "ref",
    "ref_src", "ref_url", "guccounter", "guce_referrer", "guce_referrer_sig",
    "fbclid", "gclid", "igshid", "xsec_token", "xsec_source",
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or now_utc()).astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def date_key(dt: datetime | None = None) -> str:
    """Beijing-time date used for inbox file names and daily counts."""
    return (dt or now_utc()).astimezone(CST).strftime("%Y-%m-%d")


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def canonical_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False) if k.lower() not in TRACKING_PARAMS]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def make_id(url: str, title: str = "") -> str:
    key = canonical_url(url) or title.strip().lower()
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    return s


def get_json(session: requests.Session, url: str, *, params: dict | None = None,
             headers: dict | None = None, timeout: int = 20, retries: int = 2) -> Any:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            r = session.get(url, params=params, headers=headers, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise last_err  # type: ignore[misc]


def get_text(session: requests.Session, url: str, *, params: dict | None = None,
             headers: dict | None = None, timeout: int = 20, retries: int = 2) -> str:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            r = session.get(url, params=params, headers=headers, timeout=timeout)
            r.raise_for_status()
            return r.text
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise last_err  # type: ignore[misc]


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def load_keywords() -> dict:
    return load_json(CONFIG_DIR / "keywords.json", {})


def keyword_hits(text: str, keywords: list[str]) -> list[str]:
    low = (text or "").lower()
    hits: list[str] = []
    for kw in keywords:
        k = kw.lower().strip()
        if not k:
            continue
        if k.startswith("re:"):
            try:
                if re.search(k[3:], text or "", flags=re.I):
                    hits.append(kw)
            except re.error:
                continue
        elif k in low:
            hits.append(kw)
    return hits


def escalate_score(item: dict) -> float:
    """Cheap heuristic used only to order candidates before AI scoring."""
    m = item.get("metrics") or {}
    score = 0.0
    score += min((m.get("views") or 0) / 2000.0, 15)
    score += min((m.get("likes") or 0) / 300.0, 10)
    score += min((m.get("comments") or 0) / 50.0, 8)
    score += min((m.get("stars") or 0) / 50.0, 12)
    score += min((m.get("points") or 0) / 20.0, 8)
    score += 3 * len(item.get("matched_keywords") or [])
    if item.get("platform") in ("X(索引)", "小红书(索引)"):
        score += 2
    return round(score, 2)


def parse_rss(xml_text: str, max_items: int = 30) -> list[dict]:
    """Parse RSS 2.0 / Atom feeds with stdlib only."""
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError:
        return []
    out: list[dict] = []
    channel = root.find("channel")
    if channel is not None:  # RSS 2.0
        for it in channel.findall("item")[:max_items]:
            out.append({
                "title": clean_html(it.findtext("title")),
                "link": (it.findtext("link") or "").strip(),
                "description": clean_html(it.findtext("description")),
                "pub_date": (it.findtext("pubDate") or "").strip(),
                "source": clean_html(it.findtext("source")) or clean_html(it.findtext("{*}source")),
                "author": clean_html(it.findtext("author")),
            })
        return out
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for entry in root.findall("a:entry", ns)[:max_items]:  # Atom
        link = ""
        for l in entry.findall("a:link", ns):
            if l.get("rel") in (None, "alternate"):
                link = l.get("href") or ""
                break
        out.append({
            "title": clean_html(entry.findtext("a:title", default="", namespaces=ns)),
            "link": link,
            "description": clean_html(entry.findtext("a:content", default="", namespaces=ns) or entry.findtext("a:summary", default="", namespaces=ns)),
            "pub_date": clean_html(entry.findtext("a:updated", default="", namespaces=ns) or entry.findtext("a:published", default="", namespaces=ns)),
            "source": "",
            "author": clean_html(entry.findtext("a:author/a:name", default="", namespaces=ns)),
        })
    return out


def parse_date_to_iso(value: str) -> str:
    """Best-effort RFC822 / ISO8601 to ISO8601 UTC."""
    from email.utils import parsedate_to_datetime

    value = (value or "").strip()
    if not value:
        return ""
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return iso(dt)
    except Exception:  # noqa: BLE001
        pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return iso(dt)
    except Exception:  # noqa: BLE001
        return ""


def within_hours(pub_iso: str, hours: int, ref: datetime | None = None) -> bool:
    if not pub_iso:
        return True  # unknown dates are kept; AI scoring can judge freshness
    try:
        dt = datetime.fromisoformat(pub_iso.replace("Z", "+00:00"))
        return (ref or now_utc()) - dt <= timedelta(hours=hours)
    except Exception:  # noqa: BLE001
        return True
