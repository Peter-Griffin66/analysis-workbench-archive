from app_paths import ROOT as APP_ROOT
import copy, json, unittest, tempfile, zipfile, csv, io
from pathlib import Path
from cleaning_model import clean_batch
from cleaning_export import build_tables, export_bundle

HERE = APP_ROOT


class CleaningContract(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((HERE / "demo_data.json").read_text(encoding="utf-8"))

    def result(self):
        r = clean_batch(self.data)
        self.assertIsNotNone(r, "Cleaning must return an actual result")
        return r

    def test_all_source_rows_survive_without_mutating_input(self):
        before = copy.deepcopy(self.data)
        r = self.result()
        self.assertEqual(len(r["records"]), 17)
        self.assertEqual(len({x["id"] for x in r["records"]}), 17)
        self.assertEqual(before, self.data)

    def test_duration_and_weekday_conflict_are_both_preserved(self):
        r = self.result()
        rows = {x["id"]: x for x in r["records"]}
        self.assertEqual(rows["c1:1"]["duration"], 103)
        self.assertEqual(rows["c1:2"]["duration"], 98)
        self.assertTrue(any(i["record_id"] == "c1:1" and i["issue"] == "星期不一致" for i in r["issues"]))
        self.assertTrue(any(i["record_id"] == "c1:1" and i["issue"] == "时长冲突" for i in r["issues"]))
        self.assertEqual(rows["c1:1"]["time"], "2016-02-20 19:23:21")

    def test_unknown_currency_and_counterparty_are_not_filled(self):
        rows = {x["id"]: x for x in self.result()["records"]}
        self.assertEqual(rows["f3:2"]["currency"], "")
        self.assertEqual(rows["f0:1"]["from_id"], "")

    def test_both_source_times_survive(self):
        rows = {x["id"]: x for x in self.result()["records"]}
        self.assertEqual(rows["f3:1"]["time"], "2016-02-20 23:19:21")
        self.assertEqual(rows["f3:2"]["time"], "2016-02-20 23:20:21")

    def test_invalid_amount_and_duration_do_not_become_plausible_values(self):
        self.data["groups"][5]["sources"][0]["raw"]["交易金额"]["value"] = "4,02,000"
        self.data["groups"][0]["sources"][0]["raw"]["通话时长"]["value"] = "未知1分43秒"
        rows = {x["id"]: x for x in self.result()["records"]}
        self.assertIsNone(rows["f1:1"]["amount"])
        self.assertIsNone(rows["c1:1"]["duration"])

    def test_identifier_whitespace_trim_preserves_leading_zeros(self):
        self.data["groups"][0]["sources"][0]["raw"]["用户号码"]["value"] = "  0013696801278  "
        rows = {x["id"]: x for x in self.result()["records"]}
        self.assertEqual(rows["c1:1"]["from_id"], "0013696801278")

    def test_numeric_long_account_is_flagged_not_repaired(self):
        cell = self.data["groups"][5]["sources"][0]["raw"]["本人卡号"]
        cell["value"] = 6217001820109180000
        cell["type"] = "n"
        r = self.result()
        self.assertTrue(any(i["record_id"] == "f1:1" and i["issue"] == "长标识精度风险" for i in r["issues"]))

    def test_export_tables_have_complete_scope_and_provenance(self):
        result = self.result()
        t = build_tables(result)
        self.assertIsNotNone(t)
        self.assertEqual(len(t), 5)
        self.assertEqual(len(t[0]["rows"]), 17)
        self.assertIn("来源文件", t[0]["headers"])
        self.assertIn("源行号", t[0]["headers"])
        self.assertGreater(len(t[3]["rows"]), 17)

    def test_csv_zip_preserves_conflicts_and_protects_long_ids(self):
        result = self.result()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "result.zip"
            out = export_bundle(result, target, "csv")
            self.assertIsNotNone(out)
            self.assertTrue(target.exists())
            with zipfile.ZipFile(target) as z:
                self.assertEqual(len(z.namelist()), 5)
                raw = z.read("清洗记录.csv")
                self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
                rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
            self.assertEqual(len(rows), 17)
            self.assertEqual(rows[0]["时长(秒)"], "103")
            self.assertEqual(rows[1]["时长(秒)"], "98")
            self.assertTrue(
                next(x for x in rows if x["来源记录ID"] == "f1:1")["发起标识"].startswith("'621700")
            )

    def test_export_refuses_overwrite(self):
        result = self.result()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "result.zip"
            target.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                export_bundle(result, target, "csv")
            self.assertEqual(target.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main(verbosity=2)
