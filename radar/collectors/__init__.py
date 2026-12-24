"""Cloud collectors (no login required). Each collector returns (items, note)."""
from . import bilibili, github_search, hackernews, producthunt, googlenews

COLLECTORS = {
    "bilibili": bilibili.collect,
    "github": github_search.collect,
    "hackernews": hackernews.collect,
    "producthunt": producthunt.collect,
    "googlenews": googlenews.collect,
}

__all__ = ["COLLECTORS"]
