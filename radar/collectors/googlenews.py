"""Google News RSS collector: covers news, X posts and Xiaohongshu pages indexed by Google News."""
from __future__ import annotations

import time
from urllib.parse import quote_plus

from ..common import (
    get_text, keyword_hits, load_keywords, make_id, new_session, parse_date_to_iso, parse_rss, within_hours, iso,
)

BASE = "https://news.google.com/rss/search"


def collect(max_per_query: int = 12, max_age_hours: int = 168) -> tuple[list[dict], str]:
    kw = load_keywords()
    queries = kw.get("google_news_queries", [])
    session = new_session()
    items: list[dict] = []
    note = "ok"
    for qi, q in enumerate(queries):
        url = f"{BASE}?q={quote_plus(q['q'])}&hl={q.get('hl', 'en-US')}&gl={q.get('gl', 'US')}&ceid={q.get('ceid', 'US:en')}"
        try:
            xml = get_text(session, url, timeout=25, retries=2)
        except Exception as exc:  # noqa: BLE001
            note = f"query failed: {type(exc).__name__}"
            continue
        kept = 0
        for row in parse_rss(xml, max_items=40):
            title = row["title"]
            pub = parse_date_to_iso(row["pub_date"])
            if not within_hours(pub, max_age_hours):
                continue
            hits = keyword_hits(f"{title} {row['description']}", kw.get("keywords_zh", []) + kw.get("keywords_en", []))
            if not hits:
                continue
            # Google News titles end with " - Source"
            source = row.get("source") or ""
            clean_title = title
            if source and title.endswith(" - " + source):
                clean_title = title[: -(len(source) + 3)]
            items.append({
                "id": make_id(row["link"], clean_title),
                "source": "googlenews",
                "platform": q.get("tag", "资讯"),
                "title": clean_title[:180],
                "url": row["link"],
                "author": source or row.get("author") or "",
                "published_at": pub,
                "summary": row["description"][:400] or clean_title,
                "metrics": {},
                "tags": [],
                "query": q["q"],
                "matched_keywords": hits[:6],
                "collected_at": iso(),
                "lang": "zh" if "zh" in q.get("hl", "") else "en",
            })
            kept += 1
            if kept >= max_per_query:
                break
        if qi < len(queries) - 1:
            time.sleep(1.0)
    return items, note
