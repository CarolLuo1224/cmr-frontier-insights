"""国内官网/协会列表页与巨潮公告采集器。"""
from __future__ import annotations

import datetime as dt
import html
import re
import urllib.parse
from html.parser import HTMLParser
from typing import Any

from ..models import Item, make_item
from ..util import UTC, http_get, http_get_json, load_yaml, parse_date, sha1

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
TAXONOMY = load_yaml(ROOT / "config" / "taxonomy.yaml")
KEYWORDS = TAXONOMY["domain_keywords"]["zh"] + TAXONOMY["domain_keywords"]["en"]
DATE_RE = re.compile(r"(20\d{2}[-/年]\d{1,2}[-/月]\d{1,2})")


class LinkParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.links: list[tuple[str, str, str]] = []
        self._href = ""
        self._buf: list[str] = []
        self._tail: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._buf = []
        elif tag in ("span", "div", "p", "li", "td"):
            self._tail = []

    def handle_data(self, data: str) -> None:
        if self._href:
            self._buf.append(data)
        else:
            self._tail.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href:
            title = html.unescape(" ".join(self._buf)).strip()
            self.links.append((title, urllib.parse.urljoin(self.base_url, self._href),
                               " ".join(self._tail)[-120:]))
            self._href, self._buf = "", []


def _relevant(text: str) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in KEYWORDS)


def collect_html_links(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    raw = http_get(channel["url"], timeout=25, headers={"User-Agent": ua})
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("gb18030", "replace")
    parser = LinkParser(channel["url"])
    parser.feed(text)
    out: list[Item] = []
    seen = set()
    path_filter = channel.get("path_contains", "")
    for title, link, tail in parser.links:
        if not title or len(title) < 8 or link in seen or not _relevant(title + " " + tail):
            continue
        if path_filter and path_filter not in link:
            continue
        seen.add(link)
        m = DATE_RE.search(tail)
        pub = parse_date(m.group(1)) if m else None
        if pub and pub < since:
            continue
        out.append(make_item(
            title=title, summary=tail.strip(), link=link,
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "domestic"), lang=channel.get("lang", "zh"),
            category=channel.get("category", "policy"), published_at=pub,
            weight=float(channel.get("weight", 1.0)),
        ))
    return out


def collect_cninfo(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    start = (dt.datetime.now(UTC) - dt.timedelta(days=3)).strftime("%Y-%m-%d")
    today = dt.datetime.now(UTC).strftime("%Y-%m-%d")
    form = urllib.parse.urlencode({
        "stock": "", "tabName": "fulltext", "pageSize": 30, "pageNum": 1,
        "column": "szse", "category": "", "plate": "", "seDate": f"{start}~{today}",
        "searchkey": "稀土", "secid": "", "sortName": "", "sortType": "", "isHLtitle": "true",
    }).encode("utf-8")
    data = http_get_json(
        channel["url"], data=form, timeout=25,
        headers={"User-Agent": ua, "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                 "Referer": "http://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search"},
    )
    out = []
    for rec in data.get("announcements") or []:
        title = re.sub(r"<[^>]+>", "", rec.get("announcementTitle") or "")
        adjunct = rec.get("adjunctUrl") or ""
        if not title or not adjunct:
            continue
        ms = rec.get("announcementTime")
        pub = dt.datetime.fromtimestamp(ms / 1000, UTC) if ms else None
        if pub and pub < since:
            continue
        out.append(make_item(
            title=title,
            summary=f"{rec.get('secName', '')} ({rec.get('secCode', '')}) 公告：{title}",
            link="http://static.cninfo.com.cn/" + adjunct,
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "domestic"), lang=channel.get("lang", "zh"),
            category=channel.get("category", "industry"), published_at=pub,
            weight=float(channel.get("weight", 1.0)),
        ))
    return out


AC_REI_ROW = re.compile(
    r"card_title_desc['\"][^>]*?title=['\"]([^'\"]+)['\"][^>]*?onclick=['\"]view\(\"([^\"]+)\"\)",
    re.S,
)
AC_REI_TIME = re.compile(r"card_time_desc['\"]\s*>\s*(20\d{2}-\d{2}-\d{2})")


def collect_ac_rei(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    """中国稀土行业协会首页：解析 onclick=view(UUID) 的价格指数与政策条目。"""
    raw = http_get(channel["url"], timeout=25, headers={"User-Agent": ua})
    text = raw.decode("utf-8", "replace")
    out: list[Item] = []
    for m in AC_REI_ROW.finditer(text):
        title, uid = m.group(1).strip(), m.group(2)
        tm = AC_REI_TIME.search(text, m.end(), m.end() + 200)
        pub = parse_date(tm.group(1)) if tm else None
        if pub and pub < since:
            continue
        out.append(make_item(
            title=title, summary=f"{channel['name']}发布：{title}",
            link=f"https://ac-rei.org.cn/article/{uid}",
            source=channel["name"], source_id=channel["id"],
            region=channel.get("region", "domestic"), lang=channel.get("lang", "zh"),
            category=channel.get("category", "industry"), published_at=pub,
            weight=float(channel.get("weight", 1.0)),
        ))
    return out


def collect(channel: dict, since: dt.datetime, ua: str) -> list[Item]:
    kind = channel.get("kind")
    if kind == "cninfo":
        return collect_cninfo(channel, since, ua)
    if kind == "ac_rei":
        return collect_ac_rei(channel, since, ua)
    return collect_html_links(channel, since, ua)
