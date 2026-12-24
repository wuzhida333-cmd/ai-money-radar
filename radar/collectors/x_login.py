"""X (Twitter) login-state collector. Local only; low frequency; stops on captcha/login wall."""
from __future__ import annotations

import time
from urllib.parse import quote_plus

from ..common import canonical_url, iso, keyword_hits, load_keywords, make_id
from . import browser_login


def login() -> None:
    browser_login.login_flow(
        "https://x.com/login",
        "即将打开 Chrome 登录 X。建议使用小号；扫码/输入账号完成登录后回到终端按 Enter。",
    )


def collect(max_per_query: int = 8) -> tuple[list[dict], str]:
    kw = load_keywords()
    queries = kw.get("x_login_queries", [])[:5]
    pw, context = browser_login.open_context(headless=True)
    page = context.pages[0] if context.pages else context.new_page()
    items: list[dict] = []
    note = "ok"
    try:
        for qi, query in enumerate(queries):
            url = f"https://x.com/search?q={quote_plus(query)}&f=live"
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(4000)
            except Exception as exc:  # noqa: BLE001
                note = f"goto failed: {type(exc).__name__}"
                break
            if "login" in page.url or page.locator("input[name='text']").count() > 0:
                note = "login_required"
                break
            if page.locator("text=Something went wrong").count() > 0:
                note = "rate_limited_or_blocked"
                break
            articles = page.locator("article[data-testid='tweet']")
            count = min(articles.count(), 20)
            kept = 0
            for i in range(count):
                art = articles.nth(i)
                try:
                    text = art.inner_text(timeout=3000).replace("\n", " ").strip()
                    href = ""
                    links = art.locator("a[href*='/status/']")
                    for j in range(min(links.count(), 4)):
                        h = links.nth(j).get_attribute("href") or ""
                        if "/status/" in h:
                            href = h
                            break
                except Exception:  # noqa: BLE001
                    continue
                if not href or len(text) < 15:
                    continue
                full_url = canonical_url("https://x.com" + href if href.startswith("/") else href)
                hits = keyword_hits(text, kw.get("keywords_en", []) + kw.get("keywords_zh", []))
                if not hits:
                    continue
                author = ""
                try:
                    author = art.locator("[data-testid='User-Name']").first.inner_text(timeout=1500).split("\n")[0]
                except Exception:  # noqa: BLE001
                    pass
                items.append({
                    "id": make_id(full_url),
                    "source": "x_login",
                    "platform": "X",
                    "title": text[:120],
                    "url": full_url,
                    "author": author,
                    "published_at": "",
                    "summary": text[:400],
                    "metrics": {},
                    "tags": [],
                    "query": query,
                    "matched_keywords": hits[:6],
                    "collected_at": iso(),
                    "lang": "zh" if any("\u4e00" <= ch <= "\u9fff" for ch in text) else "en",
                })
                kept += 1
                if kept >= max_per_query:
                    break
            if qi < len(queries) - 1:
                time.sleep(8 + 4 * qi)  # slow down to reduce risk-control
    finally:
        context.close()
        pw.stop()
    return items, note
