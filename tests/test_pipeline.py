"""离线回归测试：python -m unittest discover -s tests"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.fixture import sample_items
from src.heat.engine import build_leaderboards, cumulative_ranking
from src.normalize.entities import annotate, cluster_events, extract_entities
from src.render.daily import render_daily
from src.score.selector import score_item
from src.store import Store
from src.util import load_yaml


class TestPipeline(unittest.TestCase):
    def test_configs(self):
        sources = load_yaml(ROOT / "config" / "sources.yaml")
        taxonomy = load_yaml(ROOT / "config" / "taxonomy.yaml")
        self.assertGreaterEqual(len(sources["channels"]), 12)
        self.assertEqual(len(taxonomy["elements"]), 17)
        self.assertGreater(len(taxonomy["materials"]), 10)

    def test_entity_extraction(self):
        e = extract_entities("无重稀土 NdFeB 磁体减少 Dy 添加，工信部下达总量控制指标")
        self.assertIn("Nd", e["elements"])
        self.assertIn("Dy", e["elements"])
        self.assertIn("稀土永磁", e["materials"])
        self.assertIn("总量调控指标", e["policies"])
        self.assertIn("工信部", e["institutions"])

    def test_full_offline_pipeline(self):
        items = cluster_events([annotate(i) for i in sample_items()])
        for it in items:
            score_item(it)
        self.assertGreaterEqual(sum(1 for i in items if i.selected), 2)
        boards = build_leaderboards(items)
        self.assertGreaterEqual(len(boards["realtime"]), 2)
        self.assertGreater(len(cumulative_ranking(items)["element"]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            summary = render_daily(items, tmp)
            self.assertEqual(summary["items"], len(items))
            self.assertTrue((Path(tmp) / "daily-latest.md").exists())
            self.assertTrue((Path(tmp) / "hot.json").exists())

    def test_store_dedup(self):
        items = sample_items()
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "test.sqlite3")
            self.assertEqual(store.upsert_many(items), len(items))
            self.assertEqual(store.upsert_many(items), 0)
            store.close()


if __name__ == "__main__":
    unittest.main()
