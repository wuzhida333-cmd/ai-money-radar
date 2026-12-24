"""Xiaohongshu login-state collector. Local only; low frequency; stops on captcha/login wall."""
from __future__ import annotations

import time
from urllib.parse import quote_plus

from ..common import canonical_url, iso, keyword_hits, load_keywords, make_id
from . import browser_login


def login() -> None:
    browser_login.login_flow(
        "https://www.xiaohongshu.com/explore",
        "即将打开 Chrome 登录小红书。建议使用小号；扫码登录后回到终端按 Enter。",
    )


def collect(max_per_query: int = 8) -> tuple[list[dict], str]:
    kw = load_keywords()
    queries = kw.get("xhs_login_queries", [])[:6]
    pw, context = browser_login.open_context(headless=True)
    page = context.pages[0] if context.pages else context.new_page()
    items: list[dict] = []
    note = "ok"
    try:
        for qi, query in enumerate(queries):
            url = f"https://www.xiaohongshu.com/search_result?keyword={quote_plus(query)}&source=web_explore_feed"
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(5000)
            except Exception as exc:  # noqa: BLE001
                note = f"goto failed: {type(exc).__name__}"
                break
            body = page.locator("body").inner_text(timeout=5000)
            if "扫码登录" in body or "登录后查看" in body or "/login" in page.url:
                note = "login_required"
                break
            if "验证" in body[:300] or "安全限制" in body:
                note = "captcha_or_risk_control"
                break
            cards = page.locator("section.note-item")
            count = min(cards.count(), 30)
            kept = 0
            for i in range(count):
                card = cards.nth(i)
                try:
                    text = card.inner_text(timeout=2500).replace("\n", " ").strip()
                    href = ""
                    links = card.locator("a[href*='/explore/'], a[href*='/search_result/']")
                    for j in range(min(links.count(), 4)):
                        h = links.nth(j).get_attribute("href") or ""
                        if "/explore/" in h or "/search_result/" in h:
                            href = h
                            break
                except Exception:  # noqa: BLE001
                    continue
                if not href or len(text) < 6:
                    continue
                full_url = canonical_url("https://www.xiaohongshu.com" + href if href.startswith("/") else href)
                hits = keyword_hits(text, kw.get("keywords_zh", []))
                if not hits:
                    continue
                items.append({
                    "id": make_id(full_url),
                    "source": "xhs_login",
                    "platform": "小红书",
                    "title": text[:80],
                    "url": full_url,
                    "author": "",
                    "published_at": "",
                    "summary": text[:400],
                    "metrics": {},
                    "tags": [],
                    "query": query,
                    "matched_keywords": hits[:6],
                    "collected_at": iso(),
                    "lang": "zh",
                })
                kept += 1
                if kept >= max_per_query:
                    break
            if qi < len(queries) - 1:
                time.sleep(10 + 5 * qi)
    finally:
        context.close()
        pw.stop()
    return items, note
