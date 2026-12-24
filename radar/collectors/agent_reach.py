"""Collect X / Xiaohongshu through the open-source Agent Reach CLI (local only).

Agent Reach (https://github.com/Panniantong/Agent-Reach) reuses the login state
already present in the user's own Chrome through its dedicated browser, so no
password, cookie or QR code is handled by this script.

Prerequisites (one time, local machine):
    agent-reach add twitter
    agent-reach add xiaohongshu
    agent-reach login twitter --import-existing      # copy x.com cookies from daily Chrome
    agent-reach login xiaohongshu                    # only if xiaohongshu is not logged in Chrome

Set RADAR_AGENT_REACH=0 to disable this collector.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from ..common import canonical_url, iso, load_keywords, make_id


def _find_exe() -> str | None:
    candidates = [
        shutil.which("agent-reach"),
        str(Path.home() / ".local" / "bin" / "agent-reach.exe"),
        str(Path.home() / ".local" / "bin" / "agent-reach"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def _run(exe: str, args: list[str], timeout: int = 120) -> dict | None:
    env = dict(os.environ)
    extra = f"{Path.home() / '.local' / 'bin'};{Path.home() / '.agent-reach' / 'tools' / 'npm-global'}"
    env["PATH"] = extra + ";" + env.get("PATH", "")
    try:
        proc = subprocess.run(
            [exe, *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=env,
        )
    except Exception:  # noqa: BLE001
        return None
    out = (proc.stdout or "").strip()
    # Agent Reach prints exactly one JSON object; ignore stray log lines before it.
    start = out.find("{")
    if start < 0:
        return None
    try:
        return json.loads(out[start:])
    except Exception:  # noqa: BLE001
        return None


def _first_line(text: str, limit: int = 110) -> str:
    for line in (text or "").splitlines():
        line = line.strip()
        if len(line) >= 8:
            return line[:limit]
    return (text or "").strip()[:limit]


def _x_item(row: dict, query: str) -> dict | None:
    text = (row.get("text") or "").strip()
    url = canonical_url(row.get("url") or "")
    if not text or not url:
        return None
    return {
        "id": make_id(url),
        "source": "agent_reach_x",
        "platform": "X",
        "title": _first_line(text),
        "url": url,
        "author": row.get("author") or "",
        "published_at": row.get("published_at") or "",
        "summary": text[:600],
        "metrics": {
            "likes": row.get("likes"),
            "views": row.get("views"),
            "replies": row.get("replies"),
            "retweets": row.get("retweets"),
        },
        "tags": [],
        "query": query,
        "matched_keywords": [],
        "collected_at": iso(),
        "lang": "zh" if any("\u4e00" <= ch <= "\u9fff" for ch in text) else "en",
    }


def _xhs_item(row: dict, query: str) -> dict | None:
    text = (row.get("text") or "").strip()
    url = canonical_url(row.get("url") or "")
    if not text or not url:
        return None
    return {
        "id": make_id(url),
        "source": "agent_reach_xhs",
        "platform": "小红书",
        "title": (row.get("title") or _first_line(text))[:120],
        "url": url,
        "author": row.get("author") or "",
        "published_at": row.get("published_at") or "",
        "summary": text[:600],
        "metrics": {},
        "tags": [],
        "query": query,
        "matched_keywords": [],
        "collected_at": iso(),
        "lang": "zh",
    }


def collect(max_per_query: int = 8, xhs_queries: int = 4, x_queries: int = 4) -> tuple[list[dict], str]:
    if os.environ.get("RADAR_AGENT_REACH", "1") == "0":
        return [], "disabled"
    exe = _find_exe()
    if not exe:
        return [], "agent-reach not installed"

    kw = load_keywords()
    items: list[dict] = []
    notes: list[str] = []

    # X: real in-site search using the login copied from the user's own Chrome.
    x_queries = kw.get("x_login_queries", [])[:x_queries]
    x_ok = 0
    x_note = "ok"
    for qi, query in enumerate(x_queries):
        resp = _run(exe, ["twitter", "search", query, "--limit", str(max_per_query), "--backend", "opencli"])
        if not resp or not resp.get("ok"):
            err = ((resp or {}).get("error") or {}).get("code") or "no_output"
            x_note = err
            if err in ("NEED_LOGIN", "NEED_SETUP", "PLATFORM_BLOCKED", "RATE_LIMITED", "BUSY", "TIMEOUT"):
                break
            continue
        for row in resp.get("items") or []:
            it = _x_item(row, query)
            if it:
                items.append(it)
        x_ok += 1
        if qi < len(x_queries) - 1:
            time.sleep(8)
    notes.append(f"x={x_ok}/{len(x_queries)} {x_note}")

    # Xiaohongshu: in-site search when logged in, public-web summary fallback otherwise.
    xhs_queries_list = kw.get("xhs_login_queries", [])[:xhs_queries]
    xhs_ok = 0
    xhs_mode = "none"
    for qi, query in enumerate(xhs_queries_list):
        resp = _run(exe, ["xiaohongshu", "search", query, "--limit", str(max_per_query), "--backend", "opencli"])
        backend = "opencli"
        if not resp or not resp.get("ok"):
            resp = _run(exe, ["xiaohongshu", "search", query, "--limit", str(max_per_query), "--backend", "public-web"])
            backend = "public-web"
        if not resp or not resp.get("ok"):
            err = ((resp or {}).get("error") or {}).get("code") or "no_output"
            notes.append(f"xhs_q{qi + 1}={err}")
            if err in ("PLATFORM_BLOCKED", "RATE_LIMITED", "BUSY"):
                break
            continue
        rows = resp.get("items") or []
        kept = 0
        for row in rows:
            it = _xhs_item(row, query)
            if it:
                items.append(it)
                kept += 1
        xhs_ok += kept
        xhs_mode = backend
        if qi < len(xhs_queries_list) - 1:
            time.sleep(10)
    notes.append(f"xhs={xhs_ok} ({xhs_mode})")

    return items, "; ".join(notes)