"""X-MOL 题录导入器：将由用户自行导出的 DOI / BibTeX / CSV 题录纳入分析流程。

合规边界：
- 不绕过 X-MOL 登录墙与人机验证，不抓取 x-mol.com 站内检索结果；
- 仅解析用户自己从 X-MOL 登录态导出的题录文件（DOI、BibTeX、CSV/TSV）；
- 元数据通过 Crossref 公开接口按 DOI 补全，条目保留原始题录与 DOI 溯源。
"""
from __future__ import annotations

import csv
import io
import re
import time
from typing import Any

from ..models import Item, make_item
from ..util import clean_html, http_get_json, parse_date

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s,;\"'<>)\]}]+", re.I)
BIB_FIELD = re.compile(r"^\s*(\w+)\s*=\s*[{\"']?(.*?)[}\"']?,?\s*$", re.S | re.I)


def parse_export(text: str) -> list[dict[str, str]]:
    """解析 DOI 列表 / BibTeX / CSV(TSV) 导出文本，返回题录字典列表。"""
    text = (text or "").strip()
    if not text:
        return []
    if "@" in text and re.search(r"@\w+\s*\{", text):
        return _parse_bibtex(text)
    if re.search(r"(?im)^[^\n]*(doi|title|url|link)\s*[,;\t]", text):
        return _parse_csv(text)
    return [{"doi": d.rstrip(".")} for d in DOI_RE.findall(text)]


def _parse_bibtex(text: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for block in re.split(r"(?=@\w+\s*\{)", text):
        if not re.match(r"@\w+\s*\{", block):
            continue
        rec: dict[str, str] = {}
        for line in block.splitlines():
            m = BIB_FIELD.match(line)
            if m:
                rec[m.group(1).lower()] = m.group(2).strip().strip("{}")
        if rec.get("doi") or rec.get("title"):
            out.append(rec)
    return out


def _parse_csv(text: str) -> list[dict[str, str]]:
    first = text.splitlines()[0]
    delim = "\t" if "\t" in first and "," not in first else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    out: list[dict[str, str]] = []
    for row in reader:
        clean = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if clean.get("doi") or clean.get("title"):
            out.append(clean)
    return out


def enrich_from_crossref(records: list[dict[str, str]], ua: str = "CMR-Frontier-Insights/0.1",
                         max_lookup: int = 80) -> list[dict[str, Any]]:
    """按 DOI 查询 Crossref 补全标题、摘要、期刊与发表日期（不覆盖用户已有标题）。"""
    out: list[dict[str, Any]] = []
    done: set[str] = set()
    lookups = 0
    for rec in records:
        doi = (rec.get("doi") or "").strip().rstrip(".")
        item = dict(rec)
        item["doi"] = doi
        if doi and doi.lower() not in done and lookups < max_lookup:
            done.add(doi.lower())
            lookups += 1
            try:
                data = http_get_json(
                    "https://api.crossref.org/works/" + doi,
                    timeout=15, headers={"User-Agent": ua},
                ).get("message") or {}
                item.setdefault("title", (data.get("title") or [""])[0])
                item.setdefault("journal", (data.get("container-title") or [""])[0])
                item.setdefault("abstract", clean_html(data.get("abstract") or ""))
                item.setdefault("url", data.get("URL") or f"https://doi.org/{doi}")
                date_parts = ((data.get("published") or data.get("issued") or {}).get("date-parts") or [[]])[0]
                if date_parts:
                    item.setdefault("date", "-".join(f"{int(x):02d}" for x in date_parts[:3]))
                time.sleep(0.12)
            except Exception:
                pass
        out.append(item)
    return out


def to_items(records: list[dict[str, Any]]) -> list[Item]:
    out: list[Item] = []
    for rec in records:
        doi = (rec.get("doi") or "").strip()
        title = (rec.get("title") or "").strip() or (f"DOI {doi}" if doi else "")
        if not title:
            continue
        link = (rec.get("url") or rec.get("link") or "").strip()
        if not link and doi:
            link = f"https://doi.org/{doi}"
        if not link:
            link = "https://www.x-mol.com/zd"
        journal = (rec.get("journal") or rec.get("container") or "").strip()
        summary = (rec.get("abstract") or rec.get("summary") or "").strip()
        if journal:
            summary = f"{journal} · {summary}".strip(" ·")
        pub = parse_date(rec.get("date") or rec.get("published") or rec.get("year"))
        out.append(make_item(
            title=title, summary=summary[:1000], link=link,
            source="X-MOL 题录导入", source_id="xmol_import",
            region="domestic", lang="zh", category="paper",
            published_at=pub, weight=1.3, doi=doi,
        ))
    return out


def import_xmol(path: str, store: Any, ua: str = "CMR-Frontier-Insights/0.1") -> dict[str, int]:
    from pathlib import Path
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    records = parse_export(text)
    enriched = enrich_from_crossref(records, ua)
    items = to_items(enriched)
    inserted = store.upsert_many(items) if items else 0
    return {"parsed": len(records), "items": len(items), "inserted": inserted}
