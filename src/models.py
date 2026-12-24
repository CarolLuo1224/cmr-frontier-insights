"""统一数据模型：采集、标注、评分、热度、成刊共用同一条 Item 记录。"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
from typing import Any

from .util import UTC


@dataclasses.dataclass
class Item:
    id: str
    title: str
    summary: str
    link: str
    source: str
    source_id: str
    region: str
    lang: str
    category: str
    published_at: dt.datetime
    discovered_at: dt.datetime
    weight: float = 1.0
    doi: str = ""
    entities: dict[str, list[str]] = dataclasses.field(default_factory=dict)
    relevance: float = 0.0
    score: float = 0.0
    selected: bool = False
    evidence_level: str = ""
    needs_verification: bool = False
    recommendation_reason: str = ""
    event_key: str = ""
    score_details: dict[str, Any] = dataclasses.field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = dataclasses.asdict(self)
        data["published_at"] = self.published_at.isoformat()
        data["discovered_at"] = self.discovered_at.isoformat()
        return data

    @classmethod
    def from_row(cls, row: Any) -> "Item":
        d = dict(row)
        d["entities"] = json.loads(d.get("entities") or "{}")
        d["score_details"] = json.loads(d.get("score_details") or "{}")
        d["published_at"] = dt.datetime.fromisoformat(d["published_at"])
        d["discovered_at"] = dt.datetime.fromisoformat(d["discovered_at"])
        d["selected"] = bool(d["selected"])
        d["needs_verification"] = bool(d["needs_verification"])
        return cls(**d)


def make_item(title: str, summary: str, link: str, source: str, source_id: str,
              region: str, lang: str, category: str, published_at: dt.datetime | None,
              weight: float = 1.0, doi: str = "") -> Item:
    from .util import now_utc, sha1
    now = now_utc()
    return Item(
        id=sha1(f"{source_id}|{link or title}|{title}"),
        title=title.strip(),
        summary=summary.strip(),
        link=link.strip(),
        source=source,
        source_id=source_id,
        region=region,
        lang=lang,
        category=category,
        published_at=published_at or now,
        discovered_at=now,
        weight=weight,
        doi=doi.strip(),
    )
