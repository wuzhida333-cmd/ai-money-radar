"""Orchestrator: run collectors, prefilter, dedupe and append to data/inbox/YYYY-MM-DD.jsonl.

Examples:
  python -m radar.run_collect --sources cloud                 # GitHub Actions hourly run
  python -m radar.run_collect --sources login --login         # first-time QR login (local)
  python -m radar.run_collect --sources login                 # collect X / Xiaohongshu (local)
  python -m radar.run_collect --sources cloud --dry-run       # print stats only
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .common import (
    INBOX_DIR, DATA_DIR, date_key, escalate_score, iso, keyword_hits, load_json, load_keywords,
    make_id, save_json,
)
from .collectors import COLLECTORS

SEEN_PATH = DATA_DIR / "seen.json"


def _prefilter(item: dict, kw: dict) -> dict | None:
    text = f"{item.get('title', '')} {item.get('summary', '')}"
    neg = [w for w in kw.get("negative_filters", []) if w.lower() in text.lower()]
    if neg:
        return None
    ai_tokens = kw.get("ai_tokens", [])
    money_tokens = kw.get("money_tokens", [])
    has_ai = bool(keyword_hits(text, ai_tokens))
    has_money = bool(keyword_hits(text, money_tokens))
    source = item.get("source", "")
    # GitHub / Product Hunt / HN items already come from AI-product queries; news and search need both AI + money.
    if source in ("github", "producthunt", "hackernews"):
        if not (has_ai or has_money):
            return None
    elif not (has_ai and has_money):
        return None
    hits = item.get("matched_keywords") or keyword_hits(text, kw.get("keywords_zh", []) + kw.get("keywords_en", []))
    if not hits:
        hits = keyword_hits(text, ai_tokens + money_tokens)
    if not hits:
        return None
    item["matched_keywords"] = hits[:8]
    return item


def run(sources: str, max_new: int, dry_run: bool, login: bool) -> int:
    kw = load_keywords()
    seen: dict = load_json(SEEN_PATH, {}) or {}
    day = date_key()
    inbox = INBOX_DIR / f"{day}.jsonl"
    existing_today: set[str] = set()
    if inbox.exists():
        for line in inbox.read_text(encoding="utf-8").splitlines():
            try:
                existing_today.add(json.loads(line)["id"])
            except Exception:  # noqa: BLE001
                continue

    raw: list[dict] = []
    notes: list[str] = []
    if sources in ("cloud", "all"):
        for name, fn in COLLECTORS.items():
            try:
                items, note = fn()
            except Exception as exc:  # noqa: BLE001
                items, note = [], f"crash: {type(exc).__name__}: {exc}"
            raw.extend(items)
            notes.append(f"{name}: got={len(items)} note={note}")
    if sources in ("login", "all"):
        try:
            from .collectors import x_login, xhs_login
        except Exception as exc:  # noqa: BLE001
            notes.append(f"login import error: {exc}")
        else:
            if login:
                # login flows are interactive; run one at a time
                print("请先在终端完成登录：python -m radar.run_collect --login-only x")
                return 0
            # Preferred: Agent Reach (reuses the login already in the user's own Chrome).
            try:
                from .collectors import agent_reach
                items, note = agent_reach.collect()
                raw.extend(items)
                notes.append(f"agent_reach: got={len(items)} note={note}")
                reach_ok = "not installed" not in note
            except Exception as exc:  # noqa: BLE001
                notes.append(f"agent_reach crash: {type(exc).__name__}: {exc}")
                reach_ok = False
            # Fallback: the old Playwright collectors (need the user to scan once in their own window).
            if not reach_ok:
                for name, mod in (("x_login", x_login), ("xhs_login", xhs_login)):
                    try:
                        items, note = mod.collect()
                    except SystemExit as exc:
                        items, note = [], str(exc)
                    except Exception as exc:  # noqa: BLE001
                        items, note = [], f"crash: {type(exc).__name__}: {exc}"
                    raw.extend(items)
                    notes.append(f"{name}: got={len(items)} note={note}")

    # prefilter + dedupe
    dedup: dict[str, dict] = {}
    dropped = 0
    for item in raw:
        item = _prefilter(item, kw)
        if not item:
            dropped += 1
            continue
        if item["id"] in seen or item["id"] in existing_today:
            continue
        prev = dedup.get(item["id"])
        if prev:
            # keep the richer metrics
            if escalate_score(item) > escalate_score(prev):
                dedup[item["id"]] = item
            continue
        dedup[item["id"]] = item

    candidates = sorted(dedup.values(), key=escalate_score, reverse=True)[:max_new]
    print(f"date={day} raw={len(raw)} dropped={dropped} unique_new={len(dedup)} written={len(candidates)}")
    for n in notes:
        print(" -", n)

    if dry_run or not candidates:
        return 0

    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    with inbox.open("a", encoding="utf-8") as fh:
        for item in candidates:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            seen[item["id"]] = {
                "first_seen": item["collected_at"],
                "date": day,
                "source": item["source"],
                "title": item["title"][:90],
                "url": item["url"],
            }
    save_json(SEEN_PATH, seen)
    print(f"appended {len(candidates)} -> {inbox.relative_to(DATA_DIR.parent)}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--sources", choices=["cloud", "login", "all"], default="cloud")
    p.add_argument("--max-new", type=int, default=60)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--login", action="store_true")
    p.add_argument("--login-only", choices=["x", "xhs"], default=None)
    args = p.parse_args()
    if args.login_only:
        if args.login_only == "x":
            from .collectors import x_login
            x_login.login()
        else:
            from .collectors import xhs_login
            xhs_login.login()
        return 0
    return run(args.sources, args.max_new, args.dry_run, args.login)


if __name__ == "__main__":
    sys.exit(main())