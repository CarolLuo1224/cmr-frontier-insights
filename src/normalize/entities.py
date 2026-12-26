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

# 媒体署名不是事件主体，避免同日同媒体不同报道被归并到同一事件键
MEDIA_INSTITUTIONS = {"新华社", "人民日报", "科技日报", "中国新闻网", "央视新闻"}
# 词表里的分类名（如「合金与钢」「标准与合规」）是宽泛标签而非具体事件实体，
# 不能作为跨语种同事件归并的依据
GENERIC_LABELS = {
    str(row.get("zh", ""))
    for key in ("materials", "policies", "mechanisms")
    for row in (TAXONOMY.get(key) or [])
    if isinstance(row, dict) and row.get("zh")
}

DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", re.I)
CAS_RE = re.compile(r"\bCAS\s*(?:No\.?|#)?\s*(\d{2,7}-\d{2}-\d)\b", re.I)
POLICY_RE = re.compile(
    r"(?:(?:工信部|商务部|发改委|发改|自然资源部|海关总署|国务院|生态环境部|科技部|市场监管总局|国家能源局|公告|令)"
    r"[^\s，。；]{0,8}\s*(20\d{2})\s*[〕\]）)]?\s*年?\s*第?\s*(\d+)\s*号)"
    r"|(?<![A-Za-z0-9])(?:GB/T|GB|XB/T|YS/T|SN/T|HG/T|JB/T|SJ/T|YB/T|NB/T|ISO|ASTM)\s*(\d+(?:\.\d+)?)[-—](\d{4})\b"
)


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
        "policy_numbers": [f"{m.group(1) or m.group(3)}-{m.group(2) or m.group(4)}"
                           for m in POLICY_RE.finditer(text)],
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
    for key in ("elements", "materials"):
        core.extend(sorted(x for x in ent.get(key, []) if x not in GENERIC_LABELS)[:3])
    # 仅凭「商务部/国务院」等泛机构名会把同日不同公文误并为同一事件，
    # 因此 evt: 主键必须至少含一个具体元素或材料实体，否则交给标题相似度归并。
    if not core:
        return "item:" + item.id
    core.extend([x for x in sorted(ent.get("institutions", [])) if x not in MEDIA_INSTITUTIONS][:3])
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
        tokens.update(x for x in ent.get(key, []) if x not in MEDIA_INSTITUTIONS)
    return tokens


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?%?", text))


def _norm_title(title: str) -> str:
    return re.sub(r"[\s\W_]+", "", (title or "").lower())


def _title_tokens(title: str) -> set[str]:
    s = _norm_title(title)
    if not s:
        return set()
    # 英文按词切分；中文按二元组切分，避免单字重合造成不同新闻误并
    if re.search(r"[a-z]{3}", s):
        return set(re.findall(r"[a-z0-9]+", s))
    return {s[i:i + 2] for i in range(len(s) - 1)} or {s}


def _title_similarity(a: str, b: str) -> float:
    x, y = _title_tokens(a), _title_tokens(b)
    if not x or not y:
        return 0.0
    return len(x & y) / len(x | y)


def _time_near(a: list[Item], b: list[Item], max_hours: int) -> bool:
    ta, tb = [x.published_at for x in a], [x.published_at for x in b]
    return not (abs((max(ta) - min(tb)).total_seconds()) > max_hours * 3600
                and abs((max(tb) - min(ta)).total_seconds()) > max_hours * 3600)


def _merge_tokens(item: Item) -> set[str]:
    """跨语种同事件归并只使用稳定实体（元素/材料/政策/机构），不含通用机理词。"""
    out: set[str] = set()
    for key in ("elements", "materials", "policies", "institutions"):
        out.update(x for x in item.entities.get(key, [])
                   if x not in MEDIA_INSTITUTIONS and x not in GENERIC_LABELS)
    return out


def cluster_events(items: list[Item], max_hours: int = 72) -> list[Item]:
    """把同一事件的中英文/多源报道归并到同一个 event_key。

    两轮归并：先按核心实体 + 数字/时间共现，再按标题相似度归并
    （官媒与公众号对同一新闻常使用高度一致的标题，但未必命中实体词表）。
    """
    dedup = (load_yaml(ROOT / "config" / "heat.yaml").get("dedup") or {})
    threshold = float(dedup.get("title_similarity_threshold", 0.72))
    for _ in range(2):
        groups: dict[str, list[Item]] = {}
        for it in items:
            groups.setdefault(it.event_key or it.id, []).append(it)
        keys = list(groups.keys())
        i = 0
        while i < len(keys):
            ka = keys[i]
            if ka not in groups:
                i += 1
                continue
            merged_any = False
            for kb in keys[i + 1:]:
                if kb == ka or kb not in groups:
                    continue
                a, b = groups[ka], groups[kb]
                if not _time_near(a, b, max_hours):
                    continue
                shared = _merge_tokens(a[0]) & _merge_tokens(b[0])
                nums = _numbers(a[0].title + a[0].summary) & _numbers(b[0].title + b[0].summary)
                overlap = max(_title_similarity(x.title, y.title) for x in a for y in b)
                same_headline = overlap >= threshold
                entity_merge = len(shared) >= 2 and len(nums) >= 1
                if entity_merge or same_headline:
                    # 固定以当前组 ka 为规范键，避免把键改成 kb 后与后方重复键自并
                    merged = a + b
                    for x in merged:
                        x.event_key = ka
                    groups.pop(kb, None)
                    groups[ka] = merged
                    merged_any = True
                    break
            if not merged_any:
                i += 1
    return items
