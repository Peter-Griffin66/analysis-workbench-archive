from app_paths import ROOT as APP_ROOT
import unittest, importlib.util, json
from pathlib import Path
from PySide6.QtWidgets import QApplication


class ChartUITest(unittest.TestCase):
    def test_chart_switch_resets_selection_and_source_export_scope(self):
        self.assertIsNotNone(importlib.util.find_spec("chart_ui"), "图表工作台页面尚未实现")
        from chart_ui import ChartWindow

        app = QApplication.instance() or QApplication([])
        w = ChartWindow()
        self.assertEqual(len(w.rows), 322)
        self.assertFalse(w.grab().isNull())
        w.choose_ids([w.rows[0]["id"]], "首条测试记录")
        self.assertEqual(w.table.rowCount(), 1)
        w.change_analysis("composition")
        self.assertEqual(w.table.rowCount(), 322)
        w.kind.setCurrentIndex(1)
        self.assertEqual(w.kind.currentData(), "funds")
        self.assertEqual(len(w.rows), 364)
        w.change_analysis("flow")
        self.assertEqual(w.style.currentData(), "sankey")
        self.assertEqual(w.metric_box.currentData(), "amount")
        w.person.setCurrentIndex(0)
        self.assertEqual(w.canvas.empty_message, "净资金流向需要选择单个人物")
        w.close()


if __name__ == "__main__":
    unittest.main()
