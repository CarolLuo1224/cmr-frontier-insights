"""RSS 2.0 / Atom 采集器（含多频道串行与关键词白名单）。"""
from __future__ import annotations

import datetime as dt
import time
from typing import Any

from ..models import Item, make_item
from ..util import http_get, parse_date, parse_rss


def _keyword_match(channel: dict[str, Any], text: str) -> bool:
    words = channel.get("allow_keywords") or []
    if not words:
        return True
    low = (text or "").lower()
    return any(str(w).lower() in low for w in words)


def collect(channel: dict[str, Any], since: dt.datetime, ua: str) -> list[Item]:
    urls = channel.get("urls") or ([channel["url"]] if channel.get("url") else [])
    if not urls:
        return []
    delay = max(0.0, float(channel.get("crawl_delay_sec", 0)))
    out: list[Item] = []
    seen: set[str] = set()
    for idx, url in enumerate(urls):
        if idx and delay:
            time.sleep(delay)
        content = http_get(url, timeout=25, headers={"User-Agent": ua})
        if not content:
            continue
        for entry in parse_rss(content):
            link = entry.get("link") or ""
            title = entry.get("title") or ""
            summary = entry.get("summary", "")
            if not title or not link or link in seen:
                continue
            if not _keyword_match(channel, f"{title} {summary}"):
                continue
            pub = parse_date(entry.get("published"))
            if pub and pub < since:
                continue
            seen.add(link)
            out.append(make_item(
                title=title,
                summary=summary,
                link=link,
                source=channel["name"],
                source_id=channel["id"],
                region=channel.get("region", "overseas"),
                lang=channel.get("lang", "en"),
                category=channel.get("category", "paper"),
                published_at=pub,
                weight=float(channel.get("weight", 1.0)),
            ))
    return out
