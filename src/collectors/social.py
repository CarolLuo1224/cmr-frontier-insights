"""海外社媒官方 API 采集器：X API v2 / YouTube Data API v3。

社媒条目默认只驱动热度榜与「其余动态一览」，不进入精选（见 score/selector.py）。
凭据从环境变量读取，绝不写入配置文件或仓库。
"""
from __future__ import annotations

import datetime as dt
import os
import urllib.parse
from typing import Any

from ..models import Item, make_item
from ..util import UTC, http_get_json, parse_date


def _auth_headers(channel: dict[str, Any], ua: str) -> dict[str, str]:
    token_env = channel.get("auth_token_env", "")
    token = os.getenv(token_env, "") if token_env else ""
    if not token:
        raise RuntimeError(f"缺少环境变量 {token_env}，通道 {channel['id']} 未启用")
    return {"Authorization": f"Bearer {token}", "User-Agent": ua}


def collect_x_api(channel: dict[str, Any], since: dt.datetime, ua: str) -> list[Item]:
    """X API v2：白名单 List 时间线或近期关键词检索，附 public_metrics 互动量。"""
    headers = _auth_headers(channel, ua)
    base = "https://api.x.com/2"
    params: dict[str, Any] = {
        "tweet.fields": "created_at,public_metrics,author_id,lang",
        "max_results": int(channel.get("max_results", 100)),
        "expansions": "author_id",
        "user.fields": "name,username",
    }
    list_id = channel.get("list_id", "")
    if list_id:
        url = f"{base}/lists/{urllib.parse.quote(str(list_id))}/tweets"
    else:
        query = channel.get("query", "")
        if not query:
            raise RuntimeError(f"通道 {channel['id']} 需要配置 query 或 list_id")
        url = f"{base}/tweets/search/recent"
        params["query"] = query
    data = http_get_json(url, params=params, timeout=25, headers=headers)
    users = {u["id"]: u.get("username", "") for u in (data.get("includes") or {}).get("users", [])}
    out: list[Item] = []
    for tw in data.get("data", []):
        pub = parse_date(tw.get("created_at"))
        if pub and pub < since:
            continue
        author = users.get(tw.get("author_id", ""), "")
        m = tw.get("public_metrics") or {}
        metrics = (f"RT {m.get('retweet_count', 0)} · 赞 {m.get('like_count', 0)}"
                   f" · 回复 {m.get('reply_count', 0)} · 引用 {m.get('quote_count', 0)}")
        text = tw.get("text", "").strip()
        summary = f"@{author}: {text} | {metrics}" if author else f"{text} | {metrics}"
        link = f"https://x.com/{author}/status/{tw['id']}" if author else f"https://x.com/i/web/status/{tw['id']}"
        out.append(make_item(
            title=text[:160] or f"X post {tw['id']}",
            summary=summary, link=link,
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "overseas"), lang=channel.get("lang", "en"),
            category=channel.get("category", "social"), published_at=pub,
            weight=float(channel.get("weight", 0.8)),
        ))
    return out


def collect_youtube_api(channel: dict[str, Any], since: dt.datetime, ua: str) -> list[Item]:
    """YouTube Data API v3：按关键词检索最新视频，并补齐播放/点赞/评论统计。"""
    key_env = channel.get("auth_token_env", "CMR_YOUTUBE_API_KEY")
    key = os.getenv(key_env, "")
    if not key:
        raise RuntimeError(f"缺少环境变量 {key_env}，通道 {channel['id']} 未启用")
    base = "https://www.googleapis.com/youtube/v3"
    search_params = {
        "part": "snippet", "type": "video",
        "q": channel.get("query", "rare earth materials"),
        "order": "date", "maxResults": int(channel.get("max_results", 25)),
        "publishedAfter": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "key": key,
    }
    if channel.get("channel_id"):
        search_params["channelId"] = channel["channel_id"]
    search = http_get_json(f"{base}/search", params=search_params, timeout=25,
                           headers={"User-Agent": ua})
    videos = search.get("items", [])
    if not videos:
        return []
    ids = ",".join(v["id"]["videoId"] for v in videos if v.get("id", {}).get("videoId"))
    stats = http_get_json(f"{base}/videos", params={"part": "statistics,snippet", "id": ids, "key": key},
                          timeout=25, headers={"User-Agent": ua})
    by_id = {v["id"]: v for v in stats.get("items", [])}
    out: list[Item] = []
    for row in videos:
        vid = row.get("id", {}).get("videoId")
        if not vid:
            continue
        snip = row.get("snippet") or {}
        pub = parse_date(snip.get("publishedAt"))
        if pub and pub < since:
            continue
        detail = by_id.get(vid, {})
        st = detail.get("statistics") or {}
        metrics = (f"播放 {st.get('viewCount', 0)} · 赞 {st.get('likeCount', 0)}"
                   f" · 评论 {st.get('commentCount', 0)}")
        desc = (detail.get("snippet") or {}).get("description") or snip.get("description") or ""
        summary = f"{snip.get('channelTitle', '')} | {metrics} | {desc[:220]}"
        out.append(make_item(
            title=snip.get("title", ""), summary=summary,
            link=f"https://www.youtube.com/watch?v={vid}",
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "overseas"), lang=channel.get("lang", "en"),
            category=channel.get("category", "social"), published_at=pub,
            weight=float(channel.get("weight", 0.8)),
        ))
    return out


def collect(channel: dict[str, Any], since: dt.datetime, ua: str) -> list[Item]:
    provider = channel.get("provider", "x")
    if provider == "x":
        return collect_x_api(channel, since, ua)
    if provider == "youtube":
        return collect_youtube_api(channel, since, ua)
    raise RuntimeError(f"未知社媒 provider: {provider}")
