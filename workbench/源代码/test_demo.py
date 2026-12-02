from app_paths import ROOT as APP_ROOT
import json, unittest
from pathlib import Path
from demo_model import DemoModel


class DemoContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = DemoModel(json.loads((APP_ROOT / "demo_data.json").read_text(encoding="utf-8")))

    def test_person_evening_includes_calls_cash_and_transfer(self):
        gs = self.model.query("沈海辰", start="2016-02-20 19:00:00", end="2016-02-20 21:00:00")
        self.assertEqual({g["id"] for g in gs}, {"c1", "c2", "c3", "c4", "f0", "f1"})
        self.assertEqual(sum(len(g["sources"]) for g in gs), 11)

    def test_exact_end_is_excluded(self):
        gs = self.model.query(kinds=("funds",), start="2016-02-20 20:17:21", end="2016-02-20 20:18:21")
        self.assertEqual([g["id"] for g in gs], ["f0"])

    def test_either_source_time_is_searchable(self):
        gs = self.model.query(kinds=("funds",), start="2016-02-20 23:20:00", end="2016-02-20 23:21:00")
        self.assertEqual([g["id"] for g in gs], ["f3"])

    def test_all_funding_previews_keep_nine_sources(self):
        gs = self.model.query(kinds=("funds",))
        self.assertEqual(len(gs), 5)
        self.assertEqual(sum(len(g["sources"]) for g in gs), 9)

    def test_conflict_is_not_averaged(self):
        g = self.model.get("c1")
        self.assertIsNotNone(g)
        self.assertEqual([r["duration"] for r in g["sources"]], [103, 98])
        self.assertIn("时长冲突", g["issues"])

    def test_unknown_currency_is_preserved(self):
        g = self.model.get("f3")
        self.assertIsNotNone(g)
        self.assertEqual([r["currency"] for r in g["sources"]], ["CNY", ""])
        self.assertEqual([r["row"] for r in g["sources"]], [13, 5])


if __name__ == "__main__":
    unittest.main(verbosity=2)
