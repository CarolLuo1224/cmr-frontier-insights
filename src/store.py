"""SQLite 持久化：去重、窗口查询与运行统计。"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

from .models import Item
from .util import UTC

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    summary TEXT,
    link TEXT,
    source TEXT,
    source_id TEXT,
    region TEXT,
    lang TEXT,
    category TEXT,
    published_at TEXT,
    discovered_at TEXT,
    weight REAL,
    doi TEXT,
    entities TEXT,
    relevance REAL,
    score REAL,
    selected INTEGER,
    evidence_level TEXT,
    needs_verification INTEGER,
    recommendation_reason TEXT,
    event_key TEXT,
    score_details TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_published ON items(published_at);
CREATE INDEX IF NOT EXISTS idx_items_event ON items(event_key);
CREATE INDEX IF NOT EXISTS idx_items_source ON items(source_id);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT,
    finished_at TEXT,
    collected INTEGER,
    inserted INTEGER
);
"""

FIELDS = [
    "id", "title", "summary", "link", "source", "source_id", "region", "lang",
    "category", "published_at", "discovered_at", "weight", "doi", "entities",
    "relevance", "score", "selected", "evidence_level", "needs_verification",
    "recommendation_reason", "event_key", "score_details",
]


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(items)")}
        if "score_details" not in cols:
            self.conn.execute("ALTER TABLE items ADD COLUMN score_details TEXT")
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def upsert_many(self, items: list[Item]) -> int:
        inserted = 0
        for item in items:
            d = item.to_dict()
            d["entities"] = json.dumps(d["entities"], ensure_ascii=False)
            d["score_details"] = json.dumps(d["score_details"], ensure_ascii=False)
            d["selected"] = int(d["selected"])
            d["needs_verification"] = int(d["needs_verification"])
            cols = ",".join(FIELDS)
            marks = ",".join("?" for _ in FIELDS)
            cur = self.conn.execute(
                f"INSERT OR IGNORE INTO items ({cols}) VALUES ({marks})",
                [d[k] for k in FIELDS],
            )
            if cur.rowcount:
                inserted += 1
            elif item.doi:
                self.conn.execute(
                    "UPDATE items SET doi=? WHERE id=? AND doi=''",
                    (item.doi, item.id),
                )
        self.conn.commit()
        return inserted

    def update_item(self, item: Item) -> None:
        d = item.to_dict()
        d["entities"] = json.dumps(d["entities"], ensure_ascii=False)
        d["score_details"] = json.dumps(d["score_details"], ensure_ascii=False)
        sets = ",".join(f"{k}=?" for k in FIELDS if k != "id")
        self.conn.execute(
            f"UPDATE items SET {sets} WHERE id=?",
            [d[k] for k in FIELDS if k != "id"] + [d["id"]],
        )
        self.conn.commit()

    def get_items(self, hours: int = 168, selected_only: bool = False) -> list[Item]:
        cutoff = (dt.datetime.now(UTC) - dt.timedelta(hours=hours)).isoformat()
        sql = "SELECT * FROM items WHERE published_at >= ?"
        params: list = [cutoff]
        if selected_only:
            sql += " AND selected = 1"
        sql += " ORDER BY published_at DESC"
        return [Item.from_row(r) for r in self.conn.execute(sql, params)]

    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0])

    def log_run(self, collected: int, inserted: int) -> None:
        now = dt.datetime.now(UTC).isoformat()
        self.conn.execute(
            "INSERT INTO runs (started_at, finished_at, collected, inserted) VALUES (?,?,?,?)",
            (now, now, collected, inserted),
        )
        self.conn.commit()
