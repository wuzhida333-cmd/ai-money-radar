"""GitHub repository search collector: fresh repos that look like AI money-making products."""
from __future__ import annotations

import os
import time
from datetime import timedelta

from ..common import (
    canonical_url, get_json, iso, keyword_hits, load_keywords, make_id, new_session, now_utc,
)

API = "https://api.github.com/search/repositories"


def collect(max_per_query: int = 8, days: int = 14) -> tuple[list[dict], str]:
    kw = load_keywords()
    queries = kw.get("github_queries", [])[:10]
    session = new_session()
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    since = (now_utc() - timedelta(days=days)).strftime("%Y-%m-%d")
    items: list[dict] = []
    note = "ok"
    for qi, query in enumerate(queries):
        try:
            data = get_json(session, API, params={
                "q": f"{query} pushed:>={since} stars:>=3",
                "sort": "updated", "order": "desc", "per_page": 15,
            }, headers=headers, timeout=20, retries=1)
        except Exception as exc:  # noqa: BLE001
            note = f"stopped at query {query!r}: {type(exc).__name__}"
            break
        if "items" not in data:
            note = f"github message={data.get('message')}"
            break
        kept = 0
        for repo in data.get("items", []):
            name = repo.get("full_name") or ""
            desc = repo.get("description") or ""
            topics = " ".join(repo.get("topics") or [])
            text = f"{name} {desc} {topics}"
            hits = keyword_hits(text, kw.get("keywords_en", []) + kw.get("keywords_zh", []))
            if not hits:
                continue
            url = canonical_url(repo.get("html_url") or "")
            if not url:
                continue
            items.append({
                "id": make_id(url),
                "source": "github",
                "platform": "GitHub",
                "title": f"{name} — {desc}"[:160],
                "url": url,
                "author": (repo.get("owner") or {}).get("login") or "",
                "published_at": iso_from(repo.get("created_at")),
                "summary": (desc or " / ".join(repo.get("topics") or []))[:400],
                "metrics": {
                    "stars": int(repo.get("stargazers_count") or 0),
                    "forks": int(repo.get("forks_count") or 0),
                    "open_issues": int(repo.get("open_issues_count") or 0),
                },
                "tags": (repo.get("topics") or [])[:8],
                "query": query,
                "matched_keywords": hits[:6],
                "collected_at": iso(),
                "lang": "en" if name.isascii() and (desc or "").isascii() else "zh",
            })
            kept += 1
            if kept >= max_per_query:
                break
        if qi < len(queries) - 1:
            time.sleep(2.2)  # unauthenticated search API: 10 req/min
    return items, note


def iso_from(value: str | None) -> str:
    return (value or "").replace("Z", "")[:19] + "Z" if value else ""
