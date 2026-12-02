from app_paths import ROOT as APP_ROOT
import unittest, json, tempfile
from pathlib import Path
import openpyxl
from cleaning_model import clean_batch
from cleaning_export import export_bundle


class WorkbookExport(unittest.TestCase):
    def test_xlsx_reopens_with_exact_identifiers_and_conflicts(self):
        data = json.loads((APP_ROOT / "demo_data.json").read_text(encoding="utf-8"))
        data["groups"][0]["sources"][0]["raw"]["用户机主信息"]["value"] = "=1+1"
        data["groups"][5]["sources"][0]["raw"]["本人卡号"].update(value=6217001820109180000, type="n")
        result = clean_batch(data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "check.xlsx"
            try:
                export_bundle(result, path)
            except Exception as error:
                self.fail("Excel export must complete: " + str(error))
            w = openpyxl.load_workbook(path, data_only=False)
            self.assertEqual(w.sheetnames, ["清洗记录", "待核对问题", "处理日志", "原始字段", "导出说明"])
            s = w["清洗记录"]
            self.assertEqual(s.max_row, 18)
            rows = {row[0].value: row for row in s.iter_rows(min_row=2)}
            self.assertEqual(rows["f1:1"][5].value, "6217001820109180000")
            self.assertEqual(rows["f1:1"][5].data_type, "s")
            self.assertEqual(rows["c1:1"][7].value, 103)
            self.assertEqual(rows["c1:2"][7].value, 98)
            self.assertIsNone(rows["f3:2"][9].value)
            raw_rows = list(w["原始字段"].iter_rows(min_row=2, values_only=True))
            original = next(r for r in raw_rows if r[0] == "f1:1" and r[1] == "本人卡号")
            self.assertEqual(original[2], "6217001820109180000")
            self.assertNotEqual(rows["c1:1"][3].data_type, "f")
            self.assertEqual(s.freeze_panes, "A2")
            self.assertFalse(any(c.data_type == "f" for sheet in w for row in sheet for c in row))
            w.close()
            self.assertIsInstance(w["导出说明"]["B4"].value, str)
            self.assertIn("UTC+08:00", w["导出说明"]["B4"].value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
