"""采集器分发：按 sources.yaml 的 kind 路由到对应实现。"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from ..models import Item
from ..util import UTC
from . import bridge, rss, scholar, social, web

log = logging.getLogger("cmr.collectors")


def collect_channel(channel: dict[str, Any], since: dt.datetime | None = None,
                    ua: str = "CMR-Frontier-Insights/0.1") -> list[Item]:
    if not channel.get("enabled", True):
        return []
    since = since or (dt.datetime.now(UTC) - dt.timedelta(days=3))
    kind = channel.get("kind", "rss")
    # social_api / rss_bridge 由各自采集器按凭据或 urls_env 判定，不依赖 url 字段
    if kind not in ("social_api", "rss_bridge") and not (channel.get("url") or channel.get("urls")):
        return []
    try:
        if kind == "rss":
            raw = rss.collect(channel, since, ua)
        elif kind == "rss_bridge":
            raw = bridge.collect(channel, since, ua)
        elif kind == "social_api":
            raw = social.collect(channel, since, ua)
        elif kind in ("crossref", "arxiv", "scholar"):
            raw = scholar.collect(channel, since, ua)
        elif kind in ("html_links", "cninfo", "ac_rei", "standards_api"):
            raw = web.collect(channel, since, ua)
        else:
            log.warning("未知采集类型 %s (%s)", kind, channel["id"])
            return []
    except Exception as exc:  # 单通道失败不影响其他通道
        log.warning("采集失败 %s: %s", channel["id"], exc)
        return []
    log.info("通道 %-24s 抓取 %d 条", channel["id"], len(raw))
    return raw
