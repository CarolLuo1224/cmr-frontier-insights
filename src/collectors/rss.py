"""RSS 2.0 / Atom 采集器（含已授权的白名单 RSS 桥）。"""
from __future__ import annotations

import datetime as dt
from typing import Any

from ..models import Item, make_item
from ..util import http_get, parse_date, parse_rss


def collect(channel: dict[str, Any], since: dt.datetime, ua: str) -> list[Item]:
    content = http_get(channel["url"], timeout=25, headers={"User-Agent": ua})
    entries = parse_rss(content)
    out: list[Item] = []
    for entry in entries:
        link = entry.get("link") or ""
        title = entry.get("title") or ""
        if not title or not link:
            continue
        pub = parse_date(entry.get("published"))
        if pub and pub < since:
            continue
        out.append(make_item(
            title=title,
            summary=entry.get("summary", ""),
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
