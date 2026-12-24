"""MCP Server 协议与工具测试。"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.fixture import sample_items
from src.mcp_server import MCPServer
from src.normalize.entities import annotate, cluster_events
from src.render.daily import render_daily
from src.score.selector import score_item
from src.store import Store


class TestMCP(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        items = cluster_events([annotate(i) for i in sample_items()])
        for it in items:
            score_item(it)
        store = Store(self.data / "cmr.sqlite3")
        store.upsert_many(items)
        store.close()
        render_daily(items, self.data)
        self.srv = MCPServer(self.data)

    def tearDown(self):
        self.tmp.cleanup()

    def test_initialize_and_lists(self):
        init = self.srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(len(self.srv.handle({"id": 2, "method": "tools/list"})["result"]["tools"]), 6)
        self.assertEqual(len(self.srv.handle({"id": 3, "method": "resources/list"})["result"]["resources"]), 5)
        self.assertIsNone(self.srv.handle({"method": "notifications/initialized"}))
        self.assertEqual(self.srv.handle({"id": 4, "method": "unknown/method"})["error"]["code"], -32601)

    def test_tools_call(self):
        r = self.srv.handle({"id": 5, "method": "tools/call",
                             "params": {"name": "search_items", "arguments": {"selected_only": True}}})
        payload = json.loads(r["result"]["content"][0]["text"])
        self.assertGreater(payload["count"], 0)
        hot = self.srv.handle({"id": 6, "method": "tools/call",
                               "params": {"name": "hot_topics", "arguments": {"board": "realtime"}}})
        self.assertGreater(len(json.loads(hot["result"]["content"][0]["text"])["topics"]), 0)
        daily = self.srv.handle({"id": 7, "method": "tools/call",
                                 "params": {"name": "latest_daily", "arguments": {}}})
        self.assertIn("化学·材料·稀土前沿日报", daily["result"]["content"][0]["text"])
        sources = self.srv.handle({"id": 8, "method": "tools/call",
                                   "params": {"name": "source_status", "arguments": {}}})
        self.assertGreater(json.loads(sources["result"]["content"][0]["text"])["channels"], 12)

    def test_resources_and_prompts(self):
        res = self.srv.handle({"id": 9, "method": "resources/read", "params": {"uri": "cmr://hot-topics"}})
        self.assertIn("realtime", json.loads(res["result"]["contents"][0]["text"]))
        pr = self.srv.handle({"id": 10, "method": "prompts/get",
                              "params": {"name": "daily_brief", "arguments": {"focus": "稀土永磁"}}})
        self.assertIn("稀土永磁", pr["result"]["messages"][0]["content"]["text"])

    def test_stdio_transport(self):
        frames = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ]) + "\n"
        proc = subprocess.run([sys.executable, "-m", "src", "mcp", "--data-dir", str(self.data)],
                              cwd=ROOT, input=frames, text=True, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(l) for l in proc.stdout.strip().splitlines() if l.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "cmr-frontier-insights")
        self.assertEqual(len(lines[1]["result"]["tools"]), 6)


if __name__ == "__main__":
    unittest.main()
