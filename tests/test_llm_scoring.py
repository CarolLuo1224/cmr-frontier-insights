"""LLM 双次独立打分、分歧仲裁与降级测试（本地假 OpenAI 兼容接口）。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.fixture import sample_items
from src.score.selector import score_item
from src.store import Store

DIMS_A = {"substance": 90, "novelty": 88, "evidence": 92, "mechanism": 85, "transferability": 80}
DIMS_B = {"substance": 55, "novelty": 50, "evidence": 60, "mechanism": 45, "transferability": 55}


class _Handler(BaseHTTPRequestHandler):
    calls: list[dict] = []
    mode: str = "dual"

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(n).decode("utf-8"))
        _Handler.calls.append(req)
        user = req["messages"][-1]["content"]
        if "待仲裁维度" in user:
            dims = {"mechanism": 80, "novelty": 70}
        elif "产业分析员" in user:
            dims = DIMS_B if _Handler.mode == "dual" else DIMS_A
        else:
            dims = DIMS_A
        content = json.dumps({
            "dimensions": dims,
            "weighted_score": 0,
            "evidence_level": "peer_reviewed_experiment",
            "needs_verification": False,
            "recommendation_reason": "核验对照实验与误差棒",
            "rationale": "以原始实验数据为准",
        }, ensure_ascii=False)
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestLLMScoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        _Handler.calls.clear()
        _Handler.mode = "dual"
        os.environ["CMR_LLM_URL"] = f"http://127.0.0.1:{self.port}/v1/chat/completions"
        os.environ["CMR_LLM_KEY"] = "test-key"
        os.environ["CMR_LLM_MODEL"] = "model-a"
        os.environ["CMR_LLM_SECOND_MODEL"] = "model-b"

    def tearDown(self):
        for k in ("CMR_LLM_URL", "CMR_LLM_KEY", "CMR_LLM_MODEL", "CMR_LLM_SECOND_MODEL"):
            os.environ.pop(k, None)

    def _item(self):
        from src.normalize.entities import annotate
        it = annotate(sample_items()[0])
        return it

    def test_dual_scoring_with_arbitration(self):
        item = score_item(self._item())
        self.assertEqual(len(_Handler.calls), 3)  # A + B + 仲裁
        self.assertEqual(item.score_details["method"], "llm_dual_arbitrated")
        self.assertTrue(item.needs_verification)
        self.assertEqual(item.score_details["models"], ["model-a", "model-b"])
        self.assertEqual(item.score_details["arbitrated_dimensions"], ["mechanism", "novelty"])
        self.assertAlmostEqual(item.score, 73.25, delta=0.1)
        self.assertEqual(item.recommendation_reason, "核验对照实验与误差棒")

    def test_llm_failure_falls_back_to_heuristic(self):
        os.environ["CMR_LLM_URL"] = "http://127.0.0.1:1/unreachable"
        item = score_item(self._item())
        self.assertEqual(item.score_details["method"], "llm_fallback_heuristic")
        self.assertGreater(item.score, 0)

    def test_score_details_persisted(self):
        item = score_item(self._item())
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "test.sqlite3")
            store.upsert_many([item])
            reloaded = store.get_items(hours=10000)[0]
            self.assertEqual(reloaded.score_details["method"], "llm_dual_arbitrated")
            store.close()


if __name__ == "__main__":
    unittest.main()
