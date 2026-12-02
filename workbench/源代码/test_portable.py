import unittest, importlib.util, tempfile, hashlib, json
from pathlib import Path
from unittest.mock import patch


class PortableContract(unittest.TestCase):
    def paths(self):
        self.assertIsNotNone(importlib.util.find_spec("app_paths"), "尚未实现压缩包相对路径定位")
        import app_paths

        return app_paths

    def test_data_paths_resolve_inside_package_with_source_hashes(self):
        p = self.paths()
        data = p.load_data("chart_data.json")
        self.assertEqual(len(data["files"]), 13)
        self.assertEqual(len(data["records"]), 4226)
        for file, digest in data["files"].items():
            source = Path(file)
            self.assertTrue(source.is_relative_to(p.ROOT))
            self.assertTrue(source.is_file())
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), digest)
        self.assertTrue(all(Path(r["path"]).exists() for r in data["records"]))

    def test_loading_works_from_an_unrelated_current_directory(self):
        p = self.paths()
        with tempfile.TemporaryDirectory() as tmp, patch("pathlib.Path.cwd", return_value=Path(tmp)):
            data = p.load_data("demo_data.json")
            self.assertEqual(sum(len(g["sources"]) for g in data["groups"]), 17)
            self.assertTrue(all(Path(r["path"]).is_file() for g in data["groups"] for r in g["sources"]))

    def test_xlsx_export_needs_no_node_or_external_process(self):
        p = self.paths()
        from cleaning_model import clean_batch
        from cleaning_export import export_bundle
        import openpyxl

        with tempfile.TemporaryDirectory() as tmp, patch(
            "subprocess.run", side_effect=AssertionError("导出不得依赖外部进程")
        ):
            target = Path(tmp) / "清洗结果.xlsx"
            result = clean_batch(p.load_data("demo_data.json"))
            export_bundle(result, target)
            book = openpyxl.load_workbook(target)
            self.assertEqual(len(book.sheetnames), 5)
            self.assertEqual(book["清洗记录"].max_row, 18)
            book.close()


if __name__ == "__main__":
    unittest.main()
