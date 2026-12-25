"""学术 API 采集器：Crossref 期刊/预印本前缀、arXiv、OpenAlex。"""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import urllib.parse
from typing import Any

from ..models import Item, make_item
from ..util import UTC, http_get, http_get_json, parse_date, parse_rss

log = logging.getLogger("cmr.collectors.scholar")
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")


def _crossref_items(records: list[dict], channel: dict, since: dt.datetime) -> list[Item]:
    out = []
    for rec in records:
        title = (rec.get("title") or [""])[0]
        if not title:
            continue
        abstract = re.sub("<[^>]+>", " ", rec.get("abstract") or "")
        # 部分期刊 published 只到年月；date_field=created 时按 DOI 注册日精确追踪新上线文章
        date_obj = rec.get("published") or rec.get("issued") or {}
        if channel.get("date_field") == "created":
            date_obj = rec.get("created") or date_obj
        date_parts = (date_obj.get("date-parts") or [[]])[0]
        pub = None
        try:
            if len(date_parts) >= 3:
                pub = dt.datetime(*[int(x) for x in date_parts[:3]], tzinfo=UTC)
            elif len(date_parts) >= 2:
                pub = dt.datetime(int(date_parts[0]), int(date_parts[1]), 1, tzinfo=UTC)
            elif len(date_parts) >= 1:
                pub = dt.datetime(int(date_parts[0]), 1, 1, tzinfo=UTC)
        except (ValueError, TypeError):
            pub = None
        if pub and pub < since:
            continue
        doi = rec.get("DOI", "")
        link = rec.get("URL") or (f"https://doi.org/{doi}" if doi else "")
        out.append(make_item(
            title=title, summary=abstract, link=link,
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "overseas"), lang=channel.get("lang", "en"),
            category=channel.get("category", "paper"), published_at=pub,
            weight=float(channel.get("weight", 1.0)), doi=doi,
        ))
    return out


def collect_crossref(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    base = "https://api.crossref.org"
    if channel.get("prefix"):
        url = f"{base}/prefixes/{urllib.parse.quote(channel['prefix'])}/works"
    elif channel.get("issn"):
        url = f"{base}/journals/{channel['issn']}/works"
    else:
        url = channel["url"]
    use_created = channel.get("date_field") == "created"
    params = {
        "sort": "published", "order": "desc", "rows": 30,
        "filter": f"from-{'created' if use_created else 'pub'}-date:{since.strftime('%Y-%m-%d')}",
        "select": "DOI,URL,title,abstract,published,issued,created,container-title",
    }
    data = http_get_json(url, params=params, timeout=25,
                         headers={"User-Agent": f"{ua} (mailto:research@example.org)"})
    return _crossref_items(data.get("message", {}).get("items", []), channel, since)


def collect_arxiv(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    params = {
        "search_query": channel.get("query", "cat:cond-mat.mtrl-sci"),
        "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 30,
    }
    content = http_get(channel["url"], params=params, timeout=25, headers={"User-Agent": ua})
    out = []
    for entry in parse_rss(content):
        pub = parse_date(entry.get("published"))
        if pub and pub < since:
            continue
        m = DOI_RE.search(entry.get("summary", ""))
        out.append(make_item(
            title=entry["title"], summary=entry.get("summary", ""), link=entry["link"],
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "overseas"), lang=channel.get("lang", "en"),
            category=channel.get("category", "preprint"), published_at=pub,
            weight=float(channel.get("weight", 1.0)), doi=m.group(0) if m else "",
        ))
    return out


def collect_openalex(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    key = os.getenv("OPENALEX_API_KEY", "")
    params = {
        "filter": f"from_publication_date:{since.strftime('%Y-%m-%d')}",
        "sort": "publication_date:desc", "per-page": int(channel.get("per_page", 25)),
    }
    if channel.get("query"):
        params["search"] = channel["query"]
    if channel.get("filter"):
        params["filter"] += "," + str(channel["filter"])
    if key:
        params["api_key"] = key
    else:
        params["mailto"] = os.getenv("OPENALEX_EMAIL", "research@example.org")
    data = http_get_json(channel["url"], params=params, timeout=25, headers={"User-Agent": ua})
    out = []
    for rec in data.get("results", []):
        title = rec.get("title") or ""
        if not title:
            continue
        pub = parse_date(rec.get("publication_date"))
        if pub and pub < since:
            continue
        doi = (rec.get("doi") or "").replace("https://doi.org/", "")
        # OpenAlex 摘要为倒排索引，需要重建；此处仅取可用文本
        inv = rec.get("abstract_inverted_index") or {}
        words = []
        for w, positions in inv.items():
            for _ in positions:
                words.append((min(positions), w))
        abstract = " ".join(w for _, w in sorted(words)) if words else ""
        out.append(make_item(
            title=title, summary=abstract,
            link=doi and f"https://doi.org/{doi}" or (rec.get("primary_location") or {}).get("landing_page_url", ""),
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "overseas"), lang=channel.get("lang", "en"),
            category=channel.get("category", "paper"), published_at=pub,
            weight=float(channel.get("weight", 1.0)), doi=doi,
        ))
    return out


def collect_openalex_source(channel: dict, source_id: str, since: dt.datetime, ua: str) -> list[Item]:
    """按 OpenAlex 期刊源 ID 抓取，并以 updated_date 精确筛选近期上线/更新条目。"""
    key = os.getenv("OPENALEX_API_KEY", "")
    lookback = (since - dt.timedelta(days=45)).strftime("%Y-%m-%d")
    params = {
        "filter": f"primary_location.source.id:{source_id},from_publication_date:{lookback}",
        "sort": "updated_date:desc", "per-page": 50,
    }
    if key:
        params["api_key"] = key
    else:
        params["mailto"] = os.getenv("OPENALEX_EMAIL", "research@example.org")
    data = http_get_json("https://api.openalex.org/works", params=params, timeout=25, headers={"User-Agent": ua})
    out: list[Item] = []
    for rec in data.get("results", []):
        title = rec.get("title") or ""
        if not title:
            continue
        updated = parse_date(rec.get("updated_date"))
        if updated and updated < since:
            continue
        pub = parse_date(rec.get("created_date") or rec.get("publication_date"))
        doi = (rec.get("doi") or "").replace("https://doi.org/", "")
        inv = rec.get("abstract_inverted_index") or {}
        words = []
        for w, positions in inv.items():
            for _ in positions:
                words.append((min(positions), w))
        abstract = " ".join(w for _, w in sorted(words)) if words else ""
        out.append(make_item(
            title=title, summary=abstract,
            link=doi and f"https://doi.org/{doi}" or (rec.get("primary_location") or {}).get("landing_page_url", ""),
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "domestic"), lang=channel.get("lang", "en"),
            category=channel.get("category", "paper"), published_at=pub,
            weight=float(channel.get("weight", 1.0)), doi=doi,
        ))
    logging.getLogger("cmr.collectors").info("OpenAlex 备选源 %s 抓取 %d 条", source_id, len(out))
    return out


def collect(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    kind = channel.get("kind")
    if kind == "crossref":
        try:
            return collect_crossref(channel, since, ua)
        except Exception as exc:
            fb = channel.get("fallback_openalex_source")
            if not fb:
                raise
            log.warning("Crossref 通道 %s 失败(%s)，切换 OpenAlex 备选 %s", channel["id"], exc, fb)
            return collect_openalex_source(channel, fb, since, ua)
    if kind == "arxiv":
        return collect_arxiv(channel, since, ua)
    if kind == "scholar":
        return collect_openalex(channel, since, ua)
    return []
