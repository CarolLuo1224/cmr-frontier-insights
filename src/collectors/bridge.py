"""已授权白名单 RSS 桥采集器：微信公众号、X 白名单 List 及自建/商业桥。

设计原则：
- 只消费用户自己授权的 RSS 桥地址，不做任何平台绕过或全量爬取；
- 令牌从 .env / 环境变量注入，绝不写入 sources.yaml；
- 支持白名单账号/作者二次过滤，避免桥地址泄漏无关内容；
- 每个条目保留原始链接与来源署名，并标注合规口径。
"""
from __future__ import annotations

import datetime as dt
import logging
import os
from typing import Any

from ..models import Item, make_item
from ..util import http_get, load_dotenv, parse_date, parse_rss

log = logging.getLogger("cmr.bridge")


def bridge_urls(channel: dict[str, Any]) -> list[str]:
    """返回通道的全部 RSS 桥地址（支持 url / urls / urls_env 环境变量）。"""
    load_dotenv()
    raw = channel.get("urls") or []
    if isinstance(raw, str):
        raw = [u.strip() for u in raw.split(",") if u.strip()]
    urls = list(raw)
    env_name = channel.get("urls_env")
    if env_name:
        urls += [u.strip() for u in os.getenv(env_name, "").split(",") if u.strip()]
    single = channel.get("url")
    if single and single not in urls:
        urls.append(single)
    return [u for u in urls if u]


def auth_params(channel: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """根据通道配置从环境变量读取令牌，生成请求头与查询参数。"""
    load_dotenv()
    headers: dict[str, str] = {}
    params: dict[str, str] = {}
    env_name = channel.get("auth_token_env") or channel.get("token_env") or ""
    token = os.getenv(env_name, "").strip() if env_name else ""
    if not token:
        return headers, params
    header = channel.get("auth_header")
    if header:
        scheme = channel.get("auth_scheme", "")
        headers[header] = f"{scheme} {token}".strip() if scheme else token
    query = channel.get("auth_query_param")
    if query:
        params[query] = token
    return headers, params


def _allow_list(channel: dict[str, Any], key: str) -> list[str]:
    val = channel.get(key) or []
    if isinstance(val, str):
        return [v.strip().lower() for v in val.split(",") if v.strip()]
    return [str(v).strip().lower() for v in val if str(v).strip()]


def _passes_whitelist(channel: dict[str, Any], title: str, summary: str,
                      author: str, link: str) -> str | None:
    """返回命中的白名单标签；未命中返回 None。"""
    accounts = _allow_list(channel, "allow_accounts")
    authors = _allow_list(channel, "allow_authors")
    allowed = accounts + authors
    if allowed:
        hay = f"{author} {title} {link}".lower()
        hit = next((a for a in allowed if a in hay), None)
        if not hit:
            return None
    else:
        hit = author or None
    keywords = _allow_list(channel, "allow_keywords")
    if keywords:
        text = f"{title} {summary}".lower()
        if not any(k in text for k in keywords):
            return None
    return hit


def collect(channel: dict[str, Any], since: dt.datetime, ua: str) -> list[Item]:
    urls = bridge_urls(channel)
    if not urls:
        log.info("桥通道 %s 未配置 URL，跳过（请在 sources.yaml 或 .env 中填入授权地址）", channel["id"])
        return []
    headers, params = auth_params(channel)
    headers["User-Agent"] = ua
    out: list[Item] = []
    seen: set[str] = set()
    for url in urls:
        try:
            content = http_get(url, params=params or None, timeout=25, headers=headers)
        except Exception as exc:
            log.warning("桥通道 %s 请求失败 (%s): %s", channel["id"], url, exc)
            continue
        for entry in parse_rss(content):
            title = entry.get("title") or ""
            link = entry.get("link") or ""
            if not title or not link or link in seen:
                continue
            author = entry.get("author") or ""
            hit = _passes_whitelist(channel, title, entry.get("summary", ""), author, link)
            if hit is None:
                continue
            pub = parse_date(entry.get("published"))
            if pub and pub < since:
                continue
            source = channel["name"]
            if hit:
                source = f"{source} · {hit}"
            out.append(make_item(
                title=title,
                summary=entry.get("summary", ""),
                link=link,
                source=source,
                source_id=channel["id"],
                region=channel.get("region", "overseas"),
                lang=channel.get("lang", "en"),
                category=channel.get("category", "news"),
                published_at=pub,
                weight=float(channel.get("weight", 1.0)),
            ))
            seen.add(link)
    return out


def check_bridge(channel: dict[str, Any], ua: str = "CMR-Frontier-Insights/0.1") -> dict[str, Any]:
    """自检桥地址与鉴权配置是否可用，不写入数据库。"""
    urls = bridge_urls(channel)
    headers, params = auth_params(channel)
    has_token = bool(headers or params)
    headers["User-Agent"] = ua
    result: dict[str, Any] = {
        "id": channel["id"],
        "name": channel["name"],
        "urls": urls,
        "has_token": has_token,
        "compliance": channel.get("compliance", ""),
        "status": "unconfigured",
        "entries": 0,
    }
    if not urls:
        return result
    try:
        content = http_get(urls[0], params=params or None, timeout=20, headers=headers)
        entries = parse_rss(content)
        result["status"] = "ok" if entries else "empty_feed"
        result["entries"] = len(entries)
    except Exception as exc:
        result["status"] = "error"
        result["error"] = str(exc)
    return result
