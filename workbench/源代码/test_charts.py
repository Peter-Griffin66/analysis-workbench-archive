from app_paths import ROOT as APP_ROOT
import unittest, importlib.util, tempfile, csv, zipfile, json
from pathlib import Path


class ChartContracts(unittest.TestCase):
    def model(self):
        self.assertIsNotNone(importlib.util.find_spec("chart_model"), "图表统计模块尚未实现")
        import chart_model

        return chart_model

    def rows(self):
        base = dict(
            owner="甲",
            kind="funds",
            time="2016-02-20 20:00:00",
            currency="CNY",
            file="甲.xlsx",
            sheet="Sheet1",
            row=2,
            path="source",
            sha256="hash",
            peer_id="0012345678901234567",
            peer_name="乙",
            duration=None,
            issues=[],
        )
        return [
            dict(base, id="a", direction="in", amount="100.10"),
            dict(base, id="b", direction="out", amount="40.05"),
            dict(base, id="c", currency="", direction="in", amount="20.00"),
            dict(base, id="d", direction="out", amount=None),
            dict(base, id="e", direction="in", amount="-9.00"),
        ]

    def test_missing_currency_is_not_added_to_cny(self):
        m = self.model()
        rows = m.select_rows(self.rows(), "甲", "funds", "2016-02-20", "2016-02-20", "CNY")
        self.assertEqual([r["id"] for r in rows], ["a", "b", "d", "e"])
        v = m.build_view(rows, "composition", "amount", 8)
        self.assertEqual(v["total"], "140.15")
        self.assertEqual(v["excluded"], 2)

    def test_net_flow_uses_decimal_and_includes_both_source_sides(self):
        m = self.model()
        v = m.build_view(self.rows()[:2], "flow", "amount", 8)
        self.assertEqual(v["incoming"][0]["value"], "60.05")
        self.assertEqual(v["outgoing"], [])
        self.assertEqual(v["incoming"][0]["ids"], ["a", "b"])

    def test_identical_names_do_not_merge_accounts(self):
        m = self.model()
        rows = self.rows()[:1] + [dict(self.rows()[0], id="f", peer_id="0002")]
        self.assertEqual(len(m.build_view(rows, "ranking", "count", 8)["items"]), 2)

    def test_same_date_inclusive_and_empty_range(self):
        m = self.model()
        self.assertEqual(len(m.select_rows(self.rows(), "甲", "funds", "2016-02-20", "2016-02-20", "*")), 5)
        self.assertEqual(m.select_rows(self.rows(), "甲", "funds", "2016-02-21", "2016-02-20", "*"), [])

    def test_month_zero_filling_and_calendar_weekday(self):
        m = self.model()
        rows = [
            dict(self.rows()[0], kind="calls", duration=60, time="2016-01-01 03:00:00"),
            dict(self.rows()[1], kind="calls", duration=30, time="2016-03-01 03:00:00"),
        ]
        v = m.build_view(rows, "trend", "duration", 8)
        self.assertEqual([i["label"] for i in v["items"]], ["2016-01", "2016-02", "2016-03"])
        self.assertEqual(v["total"], "1.5")
        v = m.build_view(rows, "heat", "count", 8)
        self.assertEqual(sum(sum(float(n) for n in i["values"]) for i in v["items"]), 2)
        self.assertEqual(next(i for i in v["items"] if i["key"] == "4:3")["ids"], ["a"])
        self.assertEqual(next(i for i in v["items"] if i["key"] == "1:3")["values"], ["0", "1", "0"])

    def test_cross_currency_amounts_are_rejected(self):
        m = self.model()
        rows = self.rows()[:1] + [dict(self.rows()[1], currency="USD")]
        with self.assertRaisesRegex(ValueError, "币种"):
            m.build_view(rows, "trend", "amount")

    def test_top_rank_remainder_preserves_total_and_source_ids(self):
        m = self.model()
        rows = [dict(self.rows()[0], id=str(i), peer_id=str(i), amount=str(i + 1)) for i in range(12)]
        v = m.build_view(rows, "ranking", "amount", 5)
        self.assertEqual(len(v["items"]), 6)
        self.assertEqual(v["total"], "78")
        self.assertEqual(sorted(x for i in v["items"] for x in i["ids"]), sorted(r["id"] for r in rows))

    def test_unknown_directions_and_missing_peers_not_in_net_flow(self):
        m = self.model()
        rows = self.rows()[:2] + [
            dict(self.rows()[0], id="m", peer_id=""),
            dict(self.rows()[0], id="u", direction="unknown"),
        ]
        v = m.build_view(rows, "flow", "amount")
        self.assertEqual(v["excluded"], 2)
        self.assertEqual(v["net_change"], "60.05")

    def test_csv_export_preserves_ids_and_scope(self):
        m = self.model()
        self.assertIsNotNone(importlib.util.find_spec("chart_export"), "图表导出尚未实现")
        from chart_export import export_data

        rows = self.rows()[:2]
        v = m.build_view(rows, "composition", "amount", 8)
        with tempfile.TemporaryDirectory() as d:
            path = export_data(v, rows, {"person": "甲", "currency": "CNY"}, Path(d) / "charts.zip")
            with zipfile.ZipFile(path) as z:
                data = list(csv.reader(z.read("来源明细.csv").decode("utf-8-sig").splitlines()))
                self.assertEqual(len(data), 3)
                self.assertIn("'0012345678901234567", data[1])
                self.assertIn("筛选与统计口径.json", z.namelist())


if __name__ == "__main__":
    unittest.main()
