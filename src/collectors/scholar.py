"""学术 API 采集器：Crossref 期刊/预印本前缀、arXiv、OpenAlex。"""
from __future__ import annotations

import datetime as dt
import os
import re
import urllib.parse
from typing import Any

from ..models import Item, make_item
from ..util import UTC, http_get, http_get_json, parse_date, parse_rss

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")


def _crossref_items(records: list[dict], channel: dict, since: dt.datetime) -> list[Item]:
    out = []
    for rec in records:
        title = (rec.get("title") or [""])[0]
        if not title:
            continue
        abstract = re.sub("<[^>]+>", " ", rec.get("abstract") or "")
        date_obj = rec.get("published") or rec.get("issued") or {}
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
    params = {
        "sort": "published", "order": "desc", "rows": 30,
        "filter": f"from-pub-date:{since.strftime('%Y-%m-%d')}",
        "select": "DOI,URL,title,abstract,published,issued,container-title",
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


def collect(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    kind = channel.get("kind")
    if kind == "crossref":
        return collect_crossref(channel, since, ua)
    if kind == "arxiv":
        return collect_arxiv(channel, since, ua)
    if kind == "scholar":
        return collect_openalex(channel, since, ua)
    return []
