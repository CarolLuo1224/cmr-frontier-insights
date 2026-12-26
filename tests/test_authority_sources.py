"""微信公众号推送 / 行业标准 / 官媒新闻等权威信源与多来源整合测试。"""
import datetime as dt
import unittest
from pathlib import Path
from unittest.mock import patch

from src.collectors import web
from src.collectors.base import collect_channel
from src.heat.engine import build_leaderboards, item_heat
from src.models import make_item
from src.normalize.entities import annotate, cluster_events
from src.util import UTC, load_yaml

ROOT = Path(__file__).resolve().parents[1]

PAGE_A = """<html><body>
<a href="https://www.news.cn/tech/20261225/aaa/c.html">我国研发出己二酸绿色合成新技术</a><span>12-25</span>
<a href="https://www.news.cn/20261225/bbb/c.html">我国研发出己二酸绿色合成新技术</a><span>12-25</span>
<a href="https://www.miit.gov.cn/202612/t20261225_1.html">关于印发稀土永磁行业标准通知</a><span>2026-12-25</span>
<a href="https://www.news.cn/20261225/ccc/c.html">本地书画展在京开幕</a>
<a href="https://mp.weixin.qq.com/s/outsider">稀土新材料产业观察</a>
</body></html>"""

PAGE_B = """<html><body>
<a href="https://www.ndrc.gov.cn/xxgk/zcfb/tz/202612/t20261223_1410782.html">关于印发新型储能实施方案的通知</a>
</body></html>"""

STANDARDS_JSON = {
    "total": 2,
    "records": [
        {"code": "XB/T 533-2026", "chName": "稀土永磁材料晶界扩散用氢化铽、氢化镝",
         "pk": "abc123", "industry": "稀土", "chargeDept": "工业和信息化部",
         "recordNo": "108687-2026", "status": "现行",
         "recordDate": 1796774400000},
        {"code": "XB/T 999-2020", "chName": "旧版稀土标准",
         "pk": "old999", "industry": "稀土", "chargeDept": "工业和信息化部",
         "recordNo": "100000-2020", "status": "废止",
         "recordDate": 1609459200000},
    ],
}


class AuthoritySourcesTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_yaml(ROOT / "config" / "sources.yaml")
        self.heat = load_yaml(ROOT / "config" / "heat.yaml")
        self.by_id = {c["id"]: c for c in self.cfg["channels"]}

    def test_four_groups_configured_and_weighted(self):
        groups = {
            "wechat": ["wechat_whitelist", "wechat_rsshub"],
            "standards": ["standards_xbt", "standards_bridge"],
            "state_media": ["xinhua", "people_daily", "stdaily", "chinanews", "cctv_news"],
        }
        weights = self.heat["source_weights"]
        for removed in ("gov_policy", "ndrc_policy", "mnr_policy"):
            self.assertNotIn(removed, self.by_id)
            self.assertNotIn(removed, weights)
        for group, ids in groups.items():
            for sid in ids:
                self.assertIn(sid, self.by_id, f"{group} 缺少通道 {sid}")
                self.assertTrue(self.by_id[sid]["enabled"], f"{sid} 未启用")
                self.assertIn(sid, weights, f"{sid} 未参与热度权重")
                self.assertGreater(weights[sid], 0)
        self.assertEqual(self.by_id["standards_xbt"]["kind"], "standards_api")
        self.assertEqual(self.by_id["xinhua"]["category"], "news")
        self.assertEqual(self.by_id["standards_xbt"]["category"], "policy")
        self.assertEqual(self.by_id["wechat_rsshub"]["urls_env"], "CMR_WECHAT_RSS_URLS")

    def test_html_links_multi_url_keyword_date_and_dedup(self):
        ch = dict(self.by_id["xinhua"], max_items=10)
        since = dt.datetime(2026, 12, 20, tzinfo=UTC)
        with patch.object(web, "http_get", side_effect=[PAGE_A.encode(), PAGE_A.encode(), PAGE_B.encode()]) as get:
            items = collect_channel(ch, since, "CMR")
        self.assertEqual(get.call_count, 3)
        # 同题两链接去重、非领域词过滤、外链 host 过滤 => 仅保留 1 条己二酸报道
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "我国研发出己二酸绿色合成新技术")
        self.assertEqual(items[0].published_at.strftime("%Y-%m-%d"), "2026-12-25")
        self.assertEqual(items[0].source_id, "xinhua")
        self.assertGreaterEqual(len(items[0].summary), 30)

    def test_html_links_url_date_and_max_items(self):
        ch = dict(self.by_id["xinhua"], urls=["https://www.news.cn/"],
                  link_host_contains="", max_items=1)
        since = dt.datetime(2026, 12, 20, tzinfo=UTC)
        with patch.object(web, "http_get", return_value=PAGE_B.encode()):
            items = web.collect_html_links(ch, since, "CMR")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].published_at.strftime("%Y-%m-%d"), "2026-12-23")
        self.assertIn("储能", items[0].title)

    def test_standards_api_collect(self):
        ch = self.by_id["standards_xbt"]
        since = dt.datetime.now(UTC) - dt.timedelta(days=1)
        with patch.object(web, "http_get_json", return_value=STANDARDS_JSON) as get:
            items = web.collect_standards_api(ch, since, "CMR")
        self.assertEqual(get.call_count, len(ch["query_keys"]))
        self.assertEqual(len(items), 1)
        self.assertIn("XB/T 533-2026", items[0].title)
        self.assertEqual(items[0].link, "https://hbba.sacinfo.org.cn/stdDetail/abc123")
        self.assertEqual(items[0].source_id, "standards_xbt")
        self.assertEqual(items[0].category, "policy")
        self.assertEqual(items[0].published_at.strftime("%Y-%m-%d"), "2026-12-09")

    def test_policy_longer_half_life_and_source_weight(self):
        now = dt.datetime(2026, 12, 25, tzinfo=UTC)
        old = now - dt.timedelta(hours=72)
        policy = make_item("稀土开采总量调控指标", "", "https://a", "工信部", "miit",
                           "domestic", "zh", "policy", old, weight=1.5)
        news = make_item("稀土概念爆发", "", "https://b", "某媒体", "xinhua",
                         "domestic", "zh", "news", old, weight=1.2)
        self.assertGreater(item_heat(policy, self.heat, now), item_heat(news, self.heat, now))
        weighted = make_item("稀土标准", "", "https://c", "标准平台", "standards_xbt",
                             "domestic", "zh", "policy", now, weight=1.4)
        plain = make_item("稀土标准", "", "https://c", "标准平台", "unknown_std",
                          "domestic", "zh", "policy", now, weight=1.4)
        self.assertGreater(item_heat(weighted, self.heat, now), item_heat(plain, self.heat, now))

    def test_standard_and_policy_number_event_keys(self):
        std = make_item("XB/T 533-2026 稀土永磁材料晶界扩散用氢化铽", "", "https://s",
                        "行业标准", "standards_xbt", "domestic", "zh", "policy", None)
        pol = make_item("关于印发《十五五新型储能实施方案》的通知(发改能源〔2026〕1565号)", "", "https://p",
                        "发改委", "miit", "domestic", "zh", "policy", None)
        annotate(std)
        annotate(pol)
        self.assertIn("533-2026", std.entities["policy_numbers"])
        self.assertIn("2026-1565", pol.entities["policy_numbers"])
        self.assertTrue(std.event_key.startswith("policy:"))
        self.assertTrue(pol.event_key.startswith("policy:"))

    def test_leaderboard_items_carry_source_id(self):
        now = dt.datetime(2026, 12, 25, tzinfo=UTC)
        a = make_item("稀土永磁材料晶界扩散技术", "", "https://a", "行业标准", "standards_xbt",
                      "domestic", "zh", "policy", now, weight=1.4)
        b = make_item("Rare earth permanent magnet grain boundary diffusion", "", "https://b",
                      "SCMP", "scmp", "domestic", "en", "news", now, weight=1.2)
        annotate(a); annotate(b)
        a.event_key = b.event_key = "evt:shared"
        boards = build_leaderboards([a, b], self.heat, now)
        self.assertEqual(len(boards["realtime"]), 1)
        ids = {r["source_id"] for r in boards["realtime"][0]["items"]}
        self.assertEqual(ids, {"standards_xbt", "scmp"})

    def test_same_headline_multiple_sources_merge(self):
        now = dt.datetime(2026, 12, 25, tzinfo=UTC)
        srcs = [("xinhua", "新华网"), ("people_daily", "人民网"), ("stdaily", "科技日报")]
        items = [make_item("我国研发出己二酸绿色合成新技术",
                           "由中国科学院大连化学物理研究所研发的绿色合成新工艺。",
                           f"https://{sid}/a", name, sid, "domestic", "zh", "news", now)
                 for sid, name in srcs]
        items = cluster_events([annotate(i) for i in items])
        self.assertEqual(len({i.event_key for i in items}), 1)
        boards = build_leaderboards(items, self.heat, now)
        self.assertEqual(len(boards["realtime"]), 1)
        self.assertEqual(boards["realtime"][0]["source_count"], 3)
        self.assertEqual(len(boards["realtime"][0]["items"]), 3)

    def test_frontend_contribution_groups_and_story_view(self):
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for label in ("微信公众号推送", "行业标准", "官媒新闻", "南华早报", "X-MOL"):
            self.assertIn(label, js)
        self.assertIn("source_id: r.source_id", js)
        self.assertIn("view-story", html)
        self.assertIn("data-story", js)
        self.assertIn("story-links", js)

    def test_unrelated_gov_docs_and_generic_categories_do_not_merge(self):
        now = dt.datetime(2026, 12, 25, 10, tzinfo=UTC)
        a = make_item("中丹经贸联委会第25次会议征求意见 [已结束]", "", "https://mofcom/a",
                      "商务部", "mofcom", "domestic", "zh", "policy", now)
        b = make_item("中国—玻利维亚经贸混委会第16次会议征求意见 [已结束]", "", "https://mofcom/b",
                      "商务部", "mofcom", "domestic", "zh", "policy", now)
        c = make_item("Integrating Theory-Experiment Active Learning for Alloys", "5 samples",
                      "https://j/a", "Top Journals", "top_journals_openalex", "global", "en", "paper", now)
        d = make_item("Elastic constants of multi-component EAM alloys", "5 components",
                      "https://arxiv/a", "arXiv", "arxiv_mtrl", "global", "en", "paper", now)
        out = cluster_events([annotate(i) for i in (a, b, c, d)])
        self.assertEqual(len({i.event_key for i in out}), 4)


if __name__ == "__main__":
    unittest.main()
