"""海外社媒官方 API 通道测试：X v2 / YouTube v3 解析与社媒不进精选约束。"""
from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.collectors import base, social
from src.models import make_item
from src.normalize.entities import annotate
from src.score.selector import score_item
from src.util import UTC

NOW = dt.datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
OLD = dt.datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


class TestSocial(unittest.TestCase):
    def test_x_api_parses_metrics_and_filters_old(self):
        channel = {
            "id": "x_api_v2", "name": "X API v2 热度流", "region": "overseas",
            "lang": "en", "category": "social", "weight": 0.8, "provider": "x",
            "auth_token_env": "CMR_X_BEARER_TOKEN", "query": "rare earth",
        }
        payload = {
            "data": [
                {"id": "101", "author_id": "u1", "created_at": "2026-12-24T10:00:00Z",
                 "text": "New dysprosium-free magnet design published in Nature Materials",
                 "public_metrics": {"retweet_count": 12, "like_count": 80,
                                    "reply_count": 4, "quote_count": 2}},
                {"id": "102", "author_id": "u1", "created_at": "2026-12-01T10:00:00Z",
                 "text": "Old rare earth post", "public_metrics": {}},
            ],
            "includes": {"users": [{"id": "u1", "username": "matsci_lab"}]},
        }
        with patch.dict("os.environ", {"CMR_X_BEARER_TOKEN": "test-token"}), \
             patch.object(social, "http_get_json", return_value=payload):
            items = social.collect(channel, NOW - dt.timedelta(days=7), "UA")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].link, "https://x.com/matsci_lab/status/101")
        self.assertIn("RT 12", items[0].summary)
        self.assertIn("赞 80", items[0].summary)
        self.assertEqual(items[0].category, "social")
        self.assertEqual(items[0].published_at, dt.datetime(2026, 12, 24, 10, 0, tzinfo=UTC))

    def test_youtube_api_merges_statistics(self):
        channel = {
            "id": "youtube_api", "name": "YouTube Data API v3", "region": "overseas",
            "lang": "en", "category": "social", "weight": 0.8, "provider": "youtube",
            "auth_token_env": "CMR_YOUTUBE_API_KEY", "query": "rare earth",
        }
        search_resp = {"items": [{"id": {"videoId": "vid1"}, "snippet": {
            "title": "Rare earth separation explained", "channelTitle": "Materials Lab",
            "description": "A short primer.", "publishedAt": "2026-12-24T08:00:00Z"}}]}
        stats_resp = {"items": [{"id": "vid1", "statistics": {
            "viewCount": "12000", "likeCount": "340", "commentCount": "56"}}]}
        with patch.dict("os.environ", {"CMR_YOUTUBE_API_KEY": "test-key"}), \
             patch.object(social, "http_get_json", side_effect=[search_resp, stats_resp]):
            items = social.collect(channel, NOW - dt.timedelta(days=7), "UA")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].link, "https://www.youtube.com/watch?v=vid1")
        self.assertIn("播放 12000", items[0].summary)
        self.assertIn("评论 56", items[0].summary)

    def test_missing_token_raises(self):
        channel = {"id": "x_api_v2", "auth_token_env": "CMR_X_BEARER_TOKEN"}
        with patch.dict("os.environ", {"CMR_X_BEARER_TOKEN": ""}):
            with self.assertRaises(RuntimeError):
                social.collect_x_api(channel, NOW, "UA")

    def test_social_never_selected(self):
        item = make_item(
            title="Rare earth magnet discussion trending on X",
            summary="NdFeB dysprosium free permanent magnet breakthrough RT 50",
            link="https://x.com/u/status/1", source="X API v2 热度流", source_id="x_api_v2",
            region="overseas", lang="en", category="social", published_at=NOW,
        )
        annotate(item)
        score_item(item)
        self.assertGreater(item.score, 0)
        self.assertFalse(item.selected)

    def test_collector_dispatch(self):
        channel = {"id": "x_api_v2", "name": "X", "kind": "social_api",
                   "url": "https://api.x.com/2", "enabled": True, "provider": "x"}
        with patch.object(social, "collect", return_value=[]) as mocked:
            base.collect_channel(channel, NOW, "UA")
        mocked.assert_called_once()

    def test_social_api_without_url_is_dispatched(self):
        """X/YouTube 通道没有 url 字段，仍须进入 social.collect。"""
        channel = {"id": "x_api_v2", "name": "X", "kind": "social_api",
                   "enabled": True, "provider": "x"}
        with patch.object(social, "collect", return_value=[]) as mocked:
            base.collect_channel(channel, NOW, "UA")
        mocked.assert_called_once()

    def test_rss_bridge_without_url_is_dispatched(self):
        """仅通过 urls_env 提供地址的桥通道也须进入 bridge.collect。"""
        from src.collectors import bridge
        channel = {"id": "social_rsshub", "name": "Bridge", "kind": "rss_bridge",
                   "enabled": True, "urls_env": "CMR_SOCIAL_RSS_URLS"}
        with patch.dict("os.environ", {"CMR_SOCIAL_RSS_URLS": ""}), \
             patch.object(bridge, "collect", return_value=[]) as mocked:
            base.collect_channel(channel, NOW, "UA")
        mocked.assert_called_once()


if __name__ == "__main__":
    unittest.main()
