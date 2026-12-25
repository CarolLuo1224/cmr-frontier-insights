"""X-MOL 题录导入器与授权桥配置单元测试（离线）。"""
import unittest

from src.collectors.xmol_import import parse_export, to_items
from src.util import load_yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class XmolImportTest(unittest.TestCase):
    def test_parse_doi_list(self):
        text = "10.1038/s41586-024-00001-1\nhttps://doi.org/10.1021/jacs.4c01234\n"
        recs = parse_export(text)
        self.assertEqual([r["doi"] for r in recs],
                         ["10.1038/s41586-024-00001-1", "10.1021/jacs.4c01234"])

    def test_parse_bibtex(self):
        text = """@article{key2026,
          title = {Rare earth magnets},
          doi = {10.1038/s41586-026-00001-9},
          journal = {Nature},
          year = {2026},
          abstract = {A study of NdFeB.}
        }"""
        recs = parse_export(text)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["title"], "Rare earth magnets")
        self.assertEqual(recs[0]["doi"], "10.1038/s41586-026-00001-9")
        items = to_items(recs)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source_id, "xmol_import")
        self.assertTrue(items[0].doi)
        self.assertIn("Nature", items[0].summary)

    def test_parse_csv(self):
        text = "DOI,Title,URL\n10.1021/jacs.4c01234,Perovskite catalysis,https://doi.org/10.1021/jacs.4c01234\n"
        recs = parse_export(text)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["title"], "Perovskite catalysis")
        items = to_items(recs)
        self.assertEqual(items[0].link, "https://doi.org/10.1021/jacs.4c01234")

    def test_config_has_xmol_bridge(self):
        cfg = load_yaml(ROOT / "config" / "sources.yaml")
        ch = next((c for c in cfg["channels"] if c["id"] == "xmol_wechat_bridge"), None)
        self.assertIsNotNone(ch)
        self.assertEqual(ch["kind"], "rss_bridge")
        self.assertEqual(ch["urls_env"], "CMR_XMOL_BRIDGE_URLS")
        self.assertFalse(ch["enabled"])
        self.assertIn("X-MOL资讯", ch["allow_accounts"])


if __name__ == "__main__":
    unittest.main()
