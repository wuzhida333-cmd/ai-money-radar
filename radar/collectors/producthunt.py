"""Product Hunt Atom feed collector (public, no login)."""
from __future__ import annotations

from ..common import (
    canonical_url, get_text, iso, keyword_hits, load_keywords, make_id, new_session, parse_date_to_iso,
    parse_rss, within_hours,
)

FEED = "https://www.producthunt.com/feed"


def collect(max_items: int = 20, max_age_hours: int = 96) -> tuple[list[dict], str]:
    kw = load_keywords()
    session = new_session()
    items: list[dict] = []
    try:
        xml = get_text(session, FEED, timeout=20, retries=1)
    except Exception as exc:  # noqa: BLE001
        return [], f"feed error: {type(exc).__name__}"
    for row in parse_rss(xml, max_items=120):
        title = row["title"]
        desc = row["description"]
        pub = parse_date_to_iso(row["pub_date"])
        if not within_hours(pub, max_age_hours):
            continue
        hits = keyword_hits(f"{title} {desc}", kw.get("keywords_en", []) + kw.get("keywords_zh", []))
        if not hits:
            continue
        url = canonical_url(row["link"])
        if not url:
            continue
        items.append({
            "id": make_id(url),
            "source": "producthunt",
            "platform": "Product Hunt",
            "title": title[:160],
            "url": url,
            "author": row.get("author") or "",
            "published_at": pub,
            "summary": desc[:400],
            "metrics": {},
            "tags": [],
            "query": "producthunt-feed",
            "matched_keywords": hits[:6],
            "collected_at": iso(),
            "lang": "en",
        })
        if len(items) >= max_items:
            break
    return items, "ok"
