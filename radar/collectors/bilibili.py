"""Bilibili public search collector (cookie warm-up, low frequency, recent uploads only)."""
from __future__ import annotations

import time
from datetime import datetime

from ..common import (
    canonical_url, clean_html, get_json, iso, keyword_hits, load_keywords, make_id, new_session,
)

SEARCH_URL = "https://api.bilibili.com/x/web-interface/search/type"


def _warmup(session) -> None:
    try:
        session.get("https://www.bilibili.com/", timeout=15)
    except Exception:  # noqa: BLE001
        pass


def collect(max_per_query: int = 8, max_age_hours: int = 72, min_play: int = 300) -> tuple[list[dict], str]:
    kw = load_keywords()
    queries = kw.get("bilibili_queries", [])[:10]
    session = new_session()
    _warmup(session)
    headers = {"Referer": "https://search.bilibili.com/", "Origin": "https://search.bilibili.com"}
    items: list[dict] = []
    note = "ok"
    now = time.time()
    for qi, query in enumerate(queries):
        try:
            data = get_json(session, SEARCH_URL, params={
                "search_type": "video", "keyword": query, "order": "pubdate",
                "page": 1, "page_size": 20,
            }, headers=headers, timeout=20, retries=1)
        except Exception as exc:  # noqa: BLE001
            note = f"stopped at query {query!r}: {type(exc).__name__}"
            break
        if data.get("code") != 0:
            note = f"bilibili code={data.get('code')} message={data.get('message')}"
            break
        results = (data.get("data") or {}).get("result") or []
        kept = 0
        for v in results:
            if v.get("type") and v.get("type") != "video":
                continue
            pub = int(v.get("pubdate") or 0)
            if pub and now - pub > max_age_hours * 3600:
                continue
            play = int(v.get("play") or 0)
            if play < min_play:
                continue
            title = clean_html(v.get("title"))
            desc = clean_html(v.get("description"))
            tags = clean_html(v.get("tag"))
            text = f"{title} {tags} {desc} {query}"
            hits = keyword_hits(text, kw.get("keywords_zh", []) + kw.get("keywords_en", []))
            if not hits:
                continue
            bvid = v.get("bvid") or ""
            url = canonical_url(f"https://www.bilibili.com/video/{bvid}") if bvid else (v.get("arcurl") or "")
            if not url:
                continue
            items.append({
                "id": make_id(url),
                "source": "bilibili",
                "platform": "B站",
                "title": title,
                "url": url,
                "author": clean_html(v.get("author")),
                "published_at": iso(datetime.fromtimestamp(pub)) if pub else "",
                "summary": (desc or tags)[:400],
                "metrics": {
                    "views": play,
                    "likes": int(v.get("like") or 0),
                    "comments": int(v.get("review") or 0),
                    "favorites": int(v.get("favorites") or 0),
                    "danmaku": int(v.get("danmaku") or 0),
                },
                "tags": [t.strip() for t in tags.split(",") if t.strip()][:8],
                "query": query,
                "matched_keywords": hits[:6],
                "collected_at": iso(),
                "lang": "zh",
            })
            kept += 1
            if kept >= max_per_query:
                break
        if qi < len(queries) - 1:
            time.sleep(1.5)
    return items, note
