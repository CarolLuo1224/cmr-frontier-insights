"""南华早报（SCMP）公开 RSS 通道、多频道与关键词白名单测试。"""
import datetime as dt
import unittest
from pathlib import Path
from unittest.mock import patch

from src.collectors import rss
from src.collectors.base import collect_channel
from src.models import make_item
from src.normalize.entities import annotate
from src.util import UTC, load_yaml

ROOT = Path(__file__).resolve().parents[1]

FEED_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>SCMP</title>
  <item><title>US Congress passes sweeping chip export controls targeting China</title>
    <link>https://www.scmp.com/news/chip-controls</link>
    <pubDate>Thu, 24 Dec 2026 21:07:24 +0000</pubDate>
    <description>New export controls target advanced chips.</description></item>
  <item><title>Hong Kong hikers welcome no-show ban</title>
    <link>https://www.scmp.com/news/hikers</link>
    <pubDate>Fri, 25 Dec 2026 07:04:01 +0000</pubDate>
    <description>Weather flexibility urged.</description></item>
</channel></rss>"""


class ScmpChannelTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_yaml(ROOT / "config" / "sources.yaml")
        self.ch = next(c for c in self.cfg["channels"] if c["id"] == "scmp")

    def test_scmp_config(self):
        self.assertTrue(self.ch["enabled"])
        self.assertEqual(self.ch["kind"], "rss")
        self.assertEqual(len(self.ch["urls"]), 4)
        self.assertTrue(all(u.startswith("https://www.scmp.com/rss/") for u in self.ch["urls"]))
        self.assertEqual(self.ch["crawl_delay_sec"], 10)
        self.assertGreater(len(self.ch["allow_keywords"]), 10)
        self.assertEqual(self.ch["region"], "domestic")
        self.assertEqual(self.ch["lang"], "en")
        self.assertEqual(self.ch["category"], "news")

    def test_multi_feed_keyword_filter_and_dedup(self):
        ch = dict(self.ch, crawl_delay_sec=0)
        since = dt.datetime(2026, 12, 20, tzinfo=UTC)
        with patch.object(rss, "http_get", return_value=FEED_XML) as get:
            items = rss.collect(ch, since, "CMR")
        self.assertEqual(get.call_count, 4)
        # 白名单过滤掉徒步新闻，4 个频道同一链接只保留 1 条
        self.assertEqual(len(items), 1)
        self.assertIn("chip export controls", items[0].title)
        self.assertEqual(items[0].source_id, "scmp")

    def test_collect_channel_accepts_urls(self):
        since = dt.datetime(2026, 12, 20, tzinfo=UTC)
        with patch.object(rss, "http_get", return_value=FEED_XML):
            items = collect_channel(dict(self.ch, crawl_delay_sec=0), since, "CMR")
        self.assertEqual(len(items), 1)

    def test_scmp_headline_relevance(self):
        h = make_item("US Congress passes sweeping chip export controls targeting China", "",
                      "https://www.scmp.com/x", "南华早报", "scmp", "domestic", "en", "news", None)
        noise = make_item("Hong Kong hikers welcome no-show ban", "",
                          "https://www.scmp.com/y", "南华早报", "scmp", "domestic", "en", "news", None)
        annotate(h)
        annotate(noise)
        self.assertGreaterEqual(h.relevance, 45)
        self.assertLess(noise.relevance, 45)


if __name__ == "__main__":
    unittest.main()
