"""热度引擎：多源独立报道数 × 来源权重 × 跨语种扩散 × 时间衰减 → 实时榜与累积榜。"""
from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from ..models import Item
from ..util import load_yaml

ROOT = Path(__file__).resolve().parents[2]
HEAT = load_yaml(ROOT / "config" / "heat.yaml")


def item_heat(item: Item, cfg: dict | None = None, now: dt.datetime | None = None) -> float:
    c = cfg or HEAT
    now = now or dt.datetime.now(item.published_at.tzinfo)
    age_h = max(0.0, (now - item.published_at).total_seconds() / 3600)
    half_life = (c["formula"].get("kind_half_life_hours", {})
                 .get(item.category, c["formula"]["decay_half_life_hours"]))
    decay = math.exp(-math.log(2) * age_h / half_life)
    kind_w = c["kind_weights"].get(item.category, 1.0)
    region_w = c["region_weights"].get(item.region, 1.0)
    source_w = c.get("source_weights", {}).get(item.source_id, 1.0)
    shock = c["formula"]["price_policy_shock_bonus"] if item.category in ("policy", "industry") else 0.0
    return float(item.weight * kind_w * region_w * source_w * decay * (1 + shock))


def build_leaderboards(items: list[Item], cfg: dict | None = None,
                       now: dt.datetime | None = None) -> dict[str, list[dict]]:
    c = cfg or HEAT
    now = now or dt.datetime.now(dt.timezone.utc)
    groups: dict[str, list[Item]] = defaultdict(list)
    for it in items:
        groups[it.event_key or it.id].append(it)

    events = []
    for key, reports in groups.items():
        sources = {r.source_id for r in reports}
        if len(sources) < c["leaderboards"]["realtime_min_sources"]:
            continue
        langs = {r.lang for r in reports}
        bilingual = 1 + (c["formula"]["bilingual_bonus"] if len(langs) >= 2 else 0.0)
        base = sum(item_heat(r, c, now) for r in reports)
        score = base * bilingual * (1 + 0.15 * (len(sources) - 1))
        best = max(reports, key=lambda r: r.score or r.relevance)
        events.append({
            "event_key": key,
            "title": best.title,
            "heat": round(score, 2),
            "source_count": len(sources),
            "sources": sorted({r.source for r in reports}),
            "languages": sorted(langs),
            "selected": any(r.selected for r in reports),
            "latest_at": max(r.published_at for r in reports).isoformat(),
            "entities": best.entities,
            "items": [{"id": r.id, "title": r.title, "source": r.source,
                       "source_id": r.source_id, "link": r.link,
                       "published_at": r.published_at.isoformat(),
                       "score": r.score, "lang": r.lang}
                      for r in sorted(reports, key=lambda r: -item_heat(r, c, now))],
        })
    events.sort(key=lambda e: e["latest_at"], reverse=True)
    events.sort(key=lambda e: e["heat"], reverse=True)
    return {
        "realtime": events[:c["leaderboards"]["realtime_limit"]],
        "weekly": events[:c["leaderboards"]["weekly_limit"]],
        "monthly": events[:c["leaderboards"]["monthly_limit"]],
    }


def cumulative_ranking(items: list[Item], cfg: dict | None = None) -> dict[str, list[dict]]:
    """按近 7 天报道给元素/材料/机理/机构/政策等排名，供「累积热度榜」逐日存档。"""
    c = cfg or HEAT
    days = c["windows"]["cumulative_days"]
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    mapping = {
        "element": "elements", "material": "materials", "mechanism": "mechanisms",
        "institution": "institutions", "policy": "policies",
        "company": "institutions", "price_target": "elements",
    }
    result: dict[str, list[dict]] = {}
    for category, field in mapping.items():
        scores: dict[str, float] = defaultdict(float)
        counts: dict[str, int] = defaultdict(int)
        by_name: dict[str, list[Item]] = defaultdict(list)
        for it in items:
            if it.published_at < cutoff:
                continue
            h = item_heat(it, c)
            for name in it.entities.get(field, []):
                scores[name] += h
                counts[name] += 1
                by_name[name].append(it)
        rows = [{
            "name": k,
            "heat": round(v, 2),
            "reports": counts[k],
            "items": [{"id": r.id, "title": r.title, "source": r.source,
                       "source_id": r.source_id, "link": r.link,
                       "published_at": r.published_at.isoformat(),
                       "score": r.score}
                      for r in sorted(by_name[k], key=lambda r: -item_heat(r, c))],
        } for k, v in scores.items()]
        rows.sort(key=lambda r: -r["heat"])
        result[category] = rows[:c["leaderboards"]["cumulative_limit"]]
    return result
