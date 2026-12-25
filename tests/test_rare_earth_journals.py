"""Journal of Rare Earths 与 Rare Metals 两刊通道与领域加成测试。"""
import datetime as dt
import unittest
from pathlib import Path

from src.collectors.scholar import _crossref_items
from src.normalize.entities import DOMAIN_BOOST, annotate
from src.util import UTC, load_yaml

ROOT = Path(__file__).resolve().parents[1]


class RareEarthJournalTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_yaml(ROOT / "config" / "sources.yaml")
        self.channels = {c["id"]: c for c in self.cfg["channels"]}

    def test_both_journals_enabled(self):
        for cid, issn in [("journal_of_rare_earths", "1002-0721"), ("rare_metals", "1001-0521")]:
            ch = self.channels.get(cid)
            self.assertIsNotNone(ch)
            self.assertTrue(ch["enabled"])
            self.assertEqual(ch["kind"], "crossref")
            self.assertEqual(ch["issn"], issn)
            self.assertEqual(ch["date_field"], "created")
            self.assertEqual(ch["domain_boost"], 18)
            self.assertTrue(ch["fallback_openalex_source"].startswith("S"))
            self.assertEqual(DOMAIN_BOOST.get(cid), 18)

    def test_fallback_to_openalex_on_429(self):
        from unittest.mock import patch
        from src.collectors import scholar
        ch = self.channels["journal_of_rare_earths"]
        with patch.object(scholar, "collect_crossref", side_effect=RuntimeError("429")), \
             patch.object(scholar, "collect_openalex_source", return_value=["ok"]) as fb:
            res = scholar.collect(ch, dt.datetime.now(UTC), "CMR")
        self.assertEqual(res, ["ok"])
        fb.assert_called_once_with(ch, "S139187495", unittest.mock.ANY, "CMR")

    def test_created_date_precision(self):
        ch = {"id": "journal_of_rare_earths", "name": "Journal of Rare Earths",
              "date_field": "created", "region": "domestic", "lang": "en", "category": "paper"}
        rec = {"DOI": "10.1016/j.jre.2026.12.020", "title": ["Rare earth separation study"],
               "published": {"date-parts": [[2026, 12]]},
               "created": {"date-parts": [[2026, 12, 23]]}}
        since = dt.datetime(2026, 12, 22, tzinfo=UTC)
        items = _crossref_items([rec], ch, since)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].published_at.strftime("%Y-%m-%d"), "2026-12-23")
        self.assertEqual(items[0].doi, "10.1016/j.jre.2026.12.020")

    def test_journal_metadata_blacklisted(self):
        from src.models import make_item
        from src.score.selector import prefilter
        noise = make_item("Issue Information", "Volume 46, Issue 1", "https://doi.org/10.1002/rar2.v46.1",
                          "Rare Metals", "rare_metals", "domestic", "en", "paper", None)
        annotate(noise)
        ok, reason = prefilter(noise)
        self.assertFalse(ok)
        self.assertIn("黑名单", reason)

    def test_domain_boost_applies_only_to_specialist_journals(self):
        from src.models import make_item
        base = make_item("Rare earth separation from leachate", "Lanthanum and cerium recovery",
                         "https://doi.org/10.1016/j.jre.test", "Journal of Rare Earths",
                         "journal_of_rare_earths", "domestic", "en", "paper", None)
        other = make_item(base.title, base.summary, base.link, "Other Source",
                          "other_source", "domestic", "en", "paper", None)
        annotate(base)
        annotate(other)
        self.assertAlmostEqual(base.relevance - other.relevance, 18.0)
        self.assertLessEqual(base.relevance, 100.0)


if __name__ == "__main__":
    unittest.main()
