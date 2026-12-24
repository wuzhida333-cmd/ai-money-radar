"""Persistent Chrome profile shared by login-state collectors (local machine only)."""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

PROFILE_DIR = Path(os.environ.get("RADAR_BROWSER_PROFILE", Path.home() / ".ai-money-radar" / "chrome-profile"))


def _playwright():
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "Playwright 未安装。请先在本机执行：pip install -r requirements-login.txt"
        ) from exc
    return sync_playwright


def open_context(headless: bool = True):
    sync_playwright = _playwright()
    pw = sync_playwright().start()
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    context = pw.chromium.launch_persistent_context(
        str(PROFILE_DIR),
        channel="chrome",
        headless=headless,
        viewport={"width": 1366, "height": 900},
        locale="zh-CN",
        args=["--disable-blink-features=AutomationControlled"],
    )
    return pw, context


def login_flow(url: str, hint: str) -> None:
    print(hint)
    pw, context = open_context(headless=False)
    page = context.pages[0] if context.pages else context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception as exc:  # noqa: BLE001
        print(f"打开登录页失败：{exc}")
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    print("请在打开的 Chrome 窗口中完成扫码登录；登录成功后回到这里按 Enter 保存并关闭。")
    try:
        input()
    except EOFError:
        pass
    context.close()
    pw.stop()
    print(f"登录态已保存在本机：{PROFILE_DIR}")
