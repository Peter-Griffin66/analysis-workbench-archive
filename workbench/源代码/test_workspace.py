"""Data layer: import templates, SQLite workspace, people, two-sided matching and analyses."""

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import analysis as A
import importer
from app_paths import ROOT
from workspace import Workspace


class WorkspaceContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = Workspace(Path(cls.tmp.name) / "ws.sqlite")

    @classmethod
    def tearDownClass(cls):
        cls.ws.store.close()
        cls.tmp.cleanup()

    def event(self, src, dst, time):
        return next(
            e
            for e in self.ws.events
            if self.ws.label(e["src"]) == src and self.ws.label(e["dst"]) == dst and e["time"] == time
        )

    def test_all_source_rows_are_kept(self):
        s = self.ws.summary()
        self.assertEqual((s["files"], s["records"], s["calls"], s["funds"]), (13, 4226, 2589, 1637))
        self.assertEqual(
            sum(len(e["records"]) for e in self.ws.events), 4226 - 2
        )  # 2 rows have no parseable time

    def test_two_sided_call_keeps_conflicting_durations(self):
        e = self.event("沈海辰", "赵南星", "2016-02-20 19:23:21")
        self.assertEqual(len(e["records"]), 2)
        self.assertEqual(sorted(self.ws.by_id[r]["duration"] for r in e["records"]), [98, 103])
        self.assertEqual(e["status"], "双边存在差异")
        self.assertIn("两侧时长 103 / 98 秒", e["notes"])

    def test_two_sided_transfer_with_time_offset_and_missing_currency(self):
        e = self.event("施璐", "杨木木", "2016-02-20 23:19:21")
        self.assertEqual(e["end_time"], "2016-02-20 23:20:21")
        self.assertIn("两侧时间相差 60 秒", e["notes"])
        self.assertEqual(sorted(self.ws.by_id[r]["currency"] for r in e["records"]), ["", "CNY"])

    def test_cash_deposit_is_a_pseudo_counterparty(self):
        e = self.event("现金存入", "沈海辰", "2016-02-20 20:17:21")
        self.assertEqual(e["src"], "c:现金存入:沈海辰")
        self.assertEqual(Decimal(e["amount"]), Decimal("4050000"))

    def test_amount_sign_template_sets_direction_explicitly(self):
        rows = [r for r in self.ws.records if r["owner"] == "赵南星" and r["kind"] == "funds"]
        self.assertEqual(sum(r["direction"] == "out" for r in rows), 46)
        out = next(r for r in rows if r["direction"] == "out")
        self.assertIn("方向按导入模板规则由金额符号推定", out["notes"])
        self.assertFalse(Decimal(out["amount"]) < 0)
        self.assertNotIn("负金额待核", out["issues"])

    def test_alias_names_are_reported_not_merged(self):
        p = self.ws.entities.persons["施璐"].summary()
        self.assertIn("施路", p["alias_note"])
        self.assertIn("6222801820031050000", p["cards"])

    def test_shared_handset_is_detected(self):
        shared, multi = self.ws.entities.shared_devices()
        self.assertEqual(set(shared["448027621001111"]), {"沈海辰", "赵南星"})
        self.assertGreater(len(multi["沈海辰"]), 1)

    def test_money_trace_rebuilds_the_chain_from_all_rows(self):
        r = A.trace(self.ws, "c:现金存入:沈海辰", "down", max_hops=6, window_hours=24, min_amount=100000)
        chains = [p["chain"] for p in r["paths"]]
        self.assertIn("现金存入 → 沈海辰 → 杨晴 → 施璐 → 杨木木 → 朱离 → 拼多多平台", chains)
        up = A.trace(self.ws, "p:朱离", "up", max_hops=6, window_hours=24, min_amount=100000)
        self.assertTrue(any(p["chain"].startswith("朱离 → 杨木木 → 施璐") for p in up["paths"]))

    def test_trace_respects_time_order(self):
        r = A.trace(self.ws, "p:沈海辰", "down", max_hops=4, window_hours=24, min_amount=100000)
        for p in r["paths"]:
            times = [self.ws.event_by_id[i]["time"] for i in p["path"]]
            self.assertEqual(times, sorted(times))

    def test_network_folds_long_tail_without_losing_events(self):
        net = A.network(self.ws, "沈海辰", top_n=5)
        ids = {i for e in net["edges"] for i in e["ids"]}
        self.assertEqual(ids, {e["id"] for e in self.ws.query_events("沈海辰")})
        self.assertTrue(any(n["kind"] == "other" for n in net["nodes"]))
        self.assertTrue(all(not n["label"].startswith(("calls:", "funds:")) for n in net["nodes"]))

    def test_patterns_return_evidence(self):
        fast = A.fast_in_out(self.ws)
        self.assertTrue(any(f["person"] == "沈海辰" and f["time"] == "2016-02-20 20:17:21" for f in fast))
        for key, name, desc, fn in A.PATTERNS:
            for f in fn(self.ws)[:5]:
                self.assertTrue(f["records"], name)
                self.assertTrue(all(r in self.ws.by_id for r in f["records"]), name)

    def test_common_contacts_and_colocation(self):
        res = A.common_contacts(self.ws, ["周兰", "拼多多平台"])
        self.assertEqual(res["matrix"][("周兰", "拼多多平台")], len(res["rows"]))
        self.assertTrue(A.colocation(self.ws, 30))

    def test_cleaning_export_applies_amount_sign_template(self):
        result = importer.cleaning_result(self.ws.records)
        self.assertEqual(len(result["records"]), 4226)
        row = next(
            c
            for c in result["records"]
            if c["file"] == "赵南星(AAA).xlsx" and c["kind"] == "funds" and c["row"] == 5
        )
        self.assertEqual(row["amount"], "4997.00")
        self.assertEqual(row["direction"], "转出（按金额符号）")
        self.assertEqual(row["from_id"], "6.21754643562343e+18")
        self.assertNotIn("方向无法识别", row["issues"])
        log = [c for c in result["changes"] if c["record_id"] == row["id"]]
        self.assertIn(
            ("交易金额", "-4997.00", "4997.00"), [(c["field"], c["before"], c["after"]) for c in log]
        )
        self.assertEqual(sum(i["issue"] == "方向无法识别" for i in result["issues"]), 4)

    def test_workspace_persists_in_sqlite(self):
        again = Workspace(self.ws.store.path)
        self.assertEqual(len(again.records), 4226)
        again.store.close()


class ImporterContract(unittest.TestCase):
    def test_inspect_detects_kind_mapping_and_suggests_sign_rule(self):
        info = importer.inspect(ROOT / "测试数据" / "账单数据" / "赵南星(AAA).xlsx", [])
        self.assertEqual(info["kind"], "funds")
        self.assertEqual(info["mapping"]["own_name"], "本人户名")
        self.assertEqual(info["suggested_rule"], "amount_sign")
        self.assertIn("direction", info["missing"])
        calls = importer.inspect(ROOT / "测试数据" / "话单数据" / "张致然(AAAA).xlsx", [])
        self.assertEqual(calls["kind"], "calls")
        self.assertEqual(calls["mapping"]["duration"], "时长")
        self.assertEqual(calls["mapping"]["imei"], "IMEI")

    def test_import_into_empty_workspace_and_replace_on_reimport(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Workspace(Path(tmp) / "x.sqlite")
            ws.store.clear()
            ws.reload()
            path = ROOT / "测试数据" / "账单数据" / "杨晴（A）.xlsx"
            before = path.read_bytes()
            n = ws.import_inspections([importer.inspect(path)])
            self.assertEqual(n, 131)
            self.assertEqual(len(ws.records), 131)
            ws.import_inspections([importer.inspect(path)])
            self.assertEqual(len(ws.records), 131)  # re-import replaces, never duplicates
            self.assertEqual(path.read_bytes(), before)
            ws.store.close()

    def test_alias_mapping_for_unusual_headers(self):
        raw = {
            "交易日期": {"value": "2016-02-20 20:00:00", "cell": "A2", "type": "s"},
            "交易卡号": {"value": "1", "cell": "B2", "type": "s"},
        }
        mapping = importer.guess_mapping("funds", list(raw))
        out = importer.alias_raw(raw, "funds", mapping)
        self.assertEqual(out["交易时间"]["header"], "交易日期")
        self.assertEqual(out["本人卡号"]["value"], "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
