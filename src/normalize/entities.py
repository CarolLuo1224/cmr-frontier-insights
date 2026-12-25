"""实体归一化与事件主键：DOI / CAS / 政策文号 / 元素 / 材料 / 机理 / 机构。"""
from __future__ import annotations

import re
from typing import Any

from ..models import Item
from ..util import load_yaml, sha1

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
TAXONOMY = load_yaml(ROOT / "config" / "taxonomy.yaml")
_SOURCES = load_yaml(ROOT / "config" / "sources.yaml")
DOMAIN_BOOST = {c["id"]: float(c.get("domain_boost", 0))
                for c in _SOURCES.get("channels", []) if c.get("domain_boost")}

DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", re.I)
CAS_RE = re.compile(r"\bCAS\s*(?:No\.?|#)?\s*(\d{2,7}-\d{2}-\d)\b", re.I)
POLICY_RE = re.compile(r"(?:工信部|商务部|发改委|自然资源部|海关总署|国务院|公告|令)\s*第?\s*(20\d{2})\s*年?\s*第?\s*(\d+)\s*号")


def _safe_symbol_pattern(symbol: str) -> re.Pattern:
    return re.compile(rf"(?<![A-Za-z]){re.escape(symbol)}(?![a-z])")


def _alias_hits(text: str, aliases: list[str]) -> list[str]:
    low = text.lower()
    hits = []
    for alias in aliases:
        a = str(alias).strip()
        if not a:
            continue
        if re.search(r"[A-Za-z]", a):
            if re.search(r"(?<![A-Za-z])" + re.escape(a.lower()) + r"(?![A-Za-z])", low):
                hits.append(a)
        elif a in text:
            hits.append(a)
    return hits


def extract_entities(text: str, taxonomy: dict[str, Any] | None = None) -> dict[str, list[str]]:
    tax = taxonomy or TAXONOMY
    text = text or ""
    elements: list[str] = []
    for e in tax.get("elements", []):
        matched = e["zh"] in text or e["en"].lower() in text.lower()
        if not matched and _safe_symbol_pattern(e["symbol"]).search(text):
            matched = True
        if matched:
            elements.append(e["symbol"])

    def collect(key: str) -> list[str]:
        found = []
        for row in tax.get(key, []):
            aliases = [row.get("zh", ""), row.get("id", "")] + str(row.get("aliases", "")).split(",")
            if _alias_hits(text, aliases):
                found.append(row.get("zh") or row.get("id") or row["symbol"])
        return found

    return {
        "elements": sorted(set(elements)),
        "groups": collect("element_groups"),
        "materials": collect("materials"),
        "mechanisms": collect("mechanisms"),
        "policies": collect("policies"),
        "institutions": collect("institutions"),
        "cas": sorted(set(CAS_RE.findall(text))),
        "policy_numbers": [f"{y}-{n}" for y, n in POLICY_RE.findall(text)],
    }


def relevance_score(text: str, entities: dict[str, list[str]],
                    taxonomy: dict[str, Any] | None = None) -> float:
    tax = taxonomy or TAXONOMY
    low = (text or "").lower()
    hits = sum(1 for k in tax["domain_keywords"]["zh"] if k in text)
    hits += sum(1 for k in tax["domain_keywords"]["en"] if k.lower() in low)
    entity_hits = sum(len(v) for v in entities.values())
    score = 22 + 6 * hits + 7 * entity_hits
    if entities["elements"] and (entities["materials"] or entities["policies"]):
        score += 10
    if entities.get("policies") or entities.get("policy_numbers"):
        score += 8
    return float(min(100, score))


def event_key(item: Item, entities: dict[str, list[str]] | None = None) -> str:
    """强主键优先；否则用核心实体 + 日期做归并键。"""
    if item.doi:
        return "doi:" + item.doi.lower().rstrip("/")
    ent = entities or item.entities
    if ent.get("policy_numbers"):
        return "policy:" + ent["policy_numbers"][0]
    core = []
    for key in ("elements", "materials", "institutions"):
        core.extend(sorted(ent.get(key, []))[:3])
    if not core:
        return "item:" + item.id
    day = item.published_at.strftime("%Y-%m-%d")
    return "evt:" + sha1("|".join(sorted(set(core))) + "|" + day)[:16]


def annotate(item: Item) -> Item:
    text = f"{item.title} {item.summary}"
    if not item.doi:
        m = DOI_RE.search(text)
        item.doi = m.group(0) if m else ""
    item.entities = extract_entities(text)
    item.relevance = min(100.0, relevance_score(text, item.entities)
                         + DOMAIN_BOOST.get(item.source_id, 0.0))
    item.event_key = event_key(item, item.entities)
    return item


def _core_tokens(item: Item) -> set[str]:
    ent = item.entities
    tokens = set()
    for key in ("elements", "materials", "mechanisms", "policies", "institutions"):
        tokens.update(ent.get(key, []))
    return tokens


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?%?", text))


def cluster_events(items: list[Item], max_hours: int = 72) -> list[Item]:
    """把同一事件的中英文/多源报道归并到同一个 event_key。"""
    groups: dict[str, list[Item]] = {}
    for it in items:
        groups.setdefault(it.event_key or it.id, []).append(it)
    keys = list(groups.keys())
    for i, ka in enumerate(keys):
        if ka not in groups:
            continue
        for kb in keys[i + 1:]:
            if kb not in groups:
                continue
            a, b = groups[ka], groups[kb]
            times_a = [x.published_at for x in a]
            times_b = [x.published_at for x in b]
            if abs((max(times_a) - min(times_b)).total_seconds()) > max_hours * 3600 and \
               abs((max(times_b) - min(times_a)).total_seconds()) > max_hours * 3600:
                continue
            ta = _core_tokens(a[0]) | _core_tokens(b[0])
            shared = _core_tokens(a[0]) & _core_tokens(b[0])
            nums = _numbers(a[0].title + a[0].summary) & _numbers(b[0].title + b[0].summary)
            if len(shared) >= 2 and (len(nums) >= 1 or len(ta) >= 3):
                canonical = next((x.event_key for x in a + b if x.event_key.startswith("doi:")),
                                 next((x.event_key for x in a + b if x.event_key.startswith("policy:")), ka))
                merged = a + b
                for x in merged:
                    x.event_key = canonical
                groups[canonical] = merged
                groups.pop(ka, None)
                groups.pop(kb, None)
                break
    return items
