"""授权白名单 RSS 桥测试：本地假桥验证鉴权、白名单过滤与来源署名。"""
from __future__ import annotations

import datetime as dt
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.collectors.bridge import bridge_urls, check_bridge, collect
from src.util import UTC

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel><title>Test Bridge</title>
<item><title>无重稀土 NdFeB 磁体新路线</title><link>https://example.com/a</link>
<description>实验证实矫顽力提升 20%</description><dc:creator>稀土在线</dc:creator>
<pubDate>Thu, 24 Dec 2026 08:00:00 GMT</pubDate></item>
<item><title>某无关娱乐新闻</title><link>https://example.com/b</link>
<description>与化学材料无关</description><dc:creator>娱乐号</dc:creator>
<pubDate>Thu, 24 Dec 2026 08:00:00 GMT</pubDate></item>
</channel></rss>"""


class _Handler(BaseHTTPRequestHandler):
    seen_auth: list[str] = []

    def do_GET(self):
        _Handler.seen_auth.append(self.headers.get("Authorization", ""))
        body = FEED.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        _Handler.seen_auth.clear()
        os.environ["CMR_TEST_BRIDGE_TOKEN"] = "secret-123"
        os.environ["CMR_TEST_BRIDGE_URLS"] = f"http://127.0.0.1:{self.port}/rss"

    def tearDown(self):
        os.environ.pop("CMR_TEST_BRIDGE_TOKEN", None)
        os.environ.pop("CMR_TEST_BRIDGE_URLS", None)

    def test_bridge_urls_and_auth(self):
        ch = {"id": "t", "urls_env": "CMR_TEST_BRIDGE_URLS",
              "auth_token_env": "CMR_TEST_BRIDGE_TOKEN", "auth_header": "Authorization", "auth_scheme": "Bearer"}
        self.assertEqual(len(bridge_urls(ch)), 1)
        h, q = __import__("src.collectors.bridge", fromlist=["auth_params"]).auth_params(ch)
        self.assertEqual(h["Authorization"], "Bearer secret-123")
        self.assertEqual(q, {})

    def test_collect_with_whitelist(self):
        ch = {"id": "wechat_whitelist", "name": "微信公众号白名单 RSS 桥",
              "urls_env": "CMR_TEST_BRIDGE_URLS", "auth_token_env": "CMR_TEST_BRIDGE_TOKEN",
              "auth_header": "Authorization", "auth_scheme": "Bearer",
              "allow_accounts": ["稀土在线"], "allow_keywords": ["稀土", "磁体"],
              "region": "domestic", "lang": "zh", "category": "news", "weight": 1.0}
        since = dt.datetime.now(UTC) - dt.timedelta(days=7)
        items = collect(ch, since, "CMR-Test/1.0")
        self.assertEqual(len(items), 1)
        self.assertIn("稀土在线", items[0].source)
        self.assertIn("NdFeB", items[0].title)
        self.assertEqual(_Handler.seen_auth, ["Bearer secret-123"])

    def test_check_bridge(self):
        ch = {"id": "t", "name": "Test", "urls_env": "CMR_TEST_BRIDGE_URLS",
              "auth_token_env": "CMR_TEST_BRIDGE_TOKEN", "auth_header": "Authorization",
              "compliance": "whitelist_authorized"}
        res = check_bridge(ch)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["entries"], 2)
        self.assertTrue(res["has_token"])


if __name__ == "__main__":
    unittest.main()
