"""Hacker News (Algolia) collector."""
from __future__ import annotations

import time
from datetime import datetime

from ..common import get_json, iso, keyword_hits, load_keywords, make_id, new_session, within_hours

API = "https://hn.algolia.com/api/v1/search_by_date"


def collect(max_per_query: int = 8, max_age_hours: int = 72) -> tuple[list[dict], str]:
    kw = load_keywords()
    queries = kw.get("hn_queries", [])
    session = new_session()
    items: list[dict] = []
    note = "ok"
    for qi, query in enumerate(queries):
        try:
            data = get_json(session, API, params={
                "query": query, "tags": "story", "hitsPerPage": 25,
            }, timeout=20, retries=1)
        except Exception as exc:  # noqa: BLE001
            note = f"stopped at query {query!r}: {type(exc).__name__}"
            break
        kept = 0
        for hit in data.get("hits", []):
            title = hit.get("title") or ""
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            pub = iso(datetime.fromtimestamp(hit.get("created_at_i", 0)))
            if not within_hours(pub, max_age_hours):
                continue
            text = f"{title} {hit.get('story_text') or ''} {query}"
            hits = keyword_hits(text, kw.get("keywords_en", []) + kw.get("keywords_zh", []))
            if not hits:
                continue
            points = int(hit.get("points") or 0)
            comments = int(hit.get("num_comments") or 0)
            if points < 2 and comments < 1:
                continue
            items.append({
                "id": make_id(url),
                "source": "hackernews",
                "platform": "Hacker News",
                "title": title[:160],
                "url": url,
                "author": hit.get("author") or "",
                "published_at": pub,
                "summary": (hit.get("story_text") or f"points={points} comments={comments}")[:400],
                "metrics": {"points": points, "comments": comments},
                "tags": [],
                "query": query,
                "matched_keywords": hits[:6],
                "collected_at": iso(),
                "lang": "en",
            })
            kept += 1
            if kept >= max_per_query:
                break
        if qi < len(queries) - 1:
            time.sleep(0.5)
    return items, note
