# AI Money Radar（AI 赚钱项目 24h 雷达）

每天自动扫描 X、小红书、B 站、GitHub、Hacker News、Product Hunt、新闻资讯里的 AI 赚钱项目，去重、打分，写进飞书多维表格「AI搞钱雷达」；大哥看中后说「深挖 D-012」即可展开研究。

## 架构

```
GitHub Actions（每小时 :07，免费）
  ├─ B站公开搜索（Cookie 预热，近 72h，播放 ≥300）
  ├─ GitHub 仓库搜索（近 14 天活跃）
  ├─ Hacker News（Algolia，近 72h）
  ├─ Product Hunt Atom feed
  └─ Google News RSS（含 site:x.com / site:xiaohongshu.com 索引）
        ↓ prefilter（AI 词 + 赚钱词）+ 去重
  data/inbox/YYYY-MM-DD.jsonl + data/seen.json

本机登录态采集（可选，Playwright + 本机 Chrome，设备在线时跑）
  └─ X / 小红书 → 同一 inbox 格式

豆包云端定时任务（每天 09:10 / 13:10 / 18:10 / 21:10）
  └─ 读 inbox → 去重 → 按 rubric/scoring.md 打分 → 写飞书多维表格 → 21:10 发日报 → 处理「深挖」
```

## 目录

```
SKILL.md                     # 标准 Skill，任何 AI 可安装（触发词、流程、评分、日报格式）
rubric/scoring.md            # 七维评分模型与硬规则
templates/deep-dive.md       # 深挖报告模板
radar/
  common.py                  # 通用工具：请求、URL 规范化、RSS 解析、启发式排序
  run_collect.py             # 采集总入口
  config/keywords.json       # 关键词与查询词（可直接改）
  collectors/
    bilibili.py              # B站
    github_search.py         # GitHub
    hackernews.py            # Hacker News
    producthunt.py           # Product Hunt
    googlenews.py            # Google News（含 X/小红书索引）
    browser_login.py         # 本机 Chrome 持久化 Profile
    x_login.py / xhs_login.py# X / 小红书 登录态采集
data/inbox/YYYY-MM-DD.jsonl  # 每小时新增候选（北京时间日期）
data/seen.json               # 已采集去重指纹
.github/workflows/collect.yml# 每小时定时采集 + 自动提交
```

## 本地手动跑

```powershell
pip install -r requirements.txt
python -m radar.run_collect --sources cloud --dry-run     # 只看统计
python -m radar.run_collect --sources cloud --max-new 70  # 写入 data/inbox
```

## 登录态采集（X / 小红书，仅本机）

1. `pip install -r requirements-login.txt`（需要本机装有 Chrome）。
2. 首次扫码登录（建议用小号）：
   ```powershell
   python -m radar.run_collect --login-only x
   python -m radar.run_collect --login-only xhs
   ```
   浏览器弹出后完成扫码，回到终端按 Enter；登录态保存在 `~/.ai-money-radar/chrome-profile`，不会上传 GitHub。
3. 采集：`python -m radar.run_collect --sources login --max-new 40`
4. 日志出现 `login_required` / `captcha_or_risk_control` 即停止，重新扫码即可；不要高频跑，建议每 2–4 小时一次。
5. X / 小红书页面结构变化时，需要更新 `x_login.py` / `xhs_login.py` 里的选择器。

## 修改关键词

编辑 `radar/config/keywords.json`：
- `bilibili_queries` / `google_news_queries`：搜索词
- `keywords_zh` / `keywords_en`：相关度词表
- `ai_tokens` / `money_tokens`：硬过滤必须同时命中
- `negative_filters`：命中即丢弃

## 评分与日报

评分规则见 `rubric/scoring.md`；每次评分和日报流程见 `SKILL.md`。

## 合规与边界

- 只采集公开内容、低频访问；不绕验证码、不抓私密数据、不批量抓评论。
- 不自动私信/评论/加好友/报名/付费。
- Cookie 只存本机，不进仓库、不进日志、不进定时任务指令。
- 不保证每天都有 S/A 级项目；保证每天有去重后的新增候选和诚实评分，无新增时如实说明。
