"""Single-window workbench: every page renders, global scope drives pages, snapshots and report work."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from workspace import Workspace


class MainWindowContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        from main_window import MainWindow

        cls.w = MainWindow(Workspace(Path(cls.tmp.name) / "ws.sqlite"))
        cls.w.snapshot_dir = lambda: Path(cls.tmp.name)
        cls.w.export_dir = lambda: Path(cls.tmp.name)
        cls.w.resize(1500, 900)
        cls.w.show()
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
        cls.w.ws.store.close()
        cls.tmp.cleanup()

    def test_every_page_renders(self):
        for key, page in self.w.pages.items():
            self.w.go(key)
            self.app.processEvents()
            self.assertFalse(page.dirty, key)
            self.assertFalse(page.grab().isNull(), key)

    def test_global_person_drives_relations_and_charts(self):
        self.w.set_person("沈海辰")
        self.w.go("relations")
        page = self.w.pages["relations"]
        self.assertEqual(page.net["center"], "p:沈海辰")
        self.assertEqual(len(page.events), len(self.w.ws.query_events("沈海辰")))
        self.w.go("charts")
        self.assertEqual(self.w.pages["charts"].panel.person.currentData(), "沈海辰")
        self.assertEqual(len(self.w.pages["charts"].panel.rows), 322)
        self.w.back()
        self.assertEqual(self.w.current_key(), "relations")

    def test_edge_click_filters_events(self):
        self.w.set_person("沈海辰")
        self.w.go("relations")
        page = self.w.pages["relations"]
        edge = max(page.net["edges"], key=lambda e: e["count"])
        page.edge_clicked(edge)
        self.assertEqual(page.main_table.model.rowCount(), len(edge["ids"]))
        page.clear_edge()
        self.assertEqual(page.main_table.model.rowCount(), len(page.events))

    def test_trace_from_cash_deposit(self):
        self.w.go("trace", start="c:现金存入:沈海辰")
        page = self.w.pages["trace"]
        self.assertTrue(any("朱离" in p["chain"] for p in page.result["paths"]))
        self.assertGreater(page.paths.model.rowCount(), 0)

    def test_table_search_filters_rows(self):
        self.w.set_person("")
        self.w.go("cleaning")
        table = self.w.pages["cleaning"].main_table
        total = table.proxy.rowCount()
        table.search.setText("赵南星")
        self.assertLess(table.proxy.rowCount(), total)
        table.search.clear()

    def test_snapshot_round_trip_and_report(self):
        self.w.set_person("杨晴")
        self.w.go("relations")
        path = self.w.save_snapshot("测试快照", "备注内容")
        self.w.set_person("")
        self.w.go("overview")
        self.w.restore_snapshot(path)
        self.assertEqual(self.w.current_key(), "relations")
        self.assertEqual(self.w.scope()["person"], "杨晴")
        report = self.w.export_report(Path(self.tmp.name) / "r.html", open_after=False)
        text = report.read_text(encoding="utf-8")
        self.assertIn("通联资金分析报告", text)
        self.assertIn("备注内容", text)
        self.assertIn("data:image/png;base64,", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
