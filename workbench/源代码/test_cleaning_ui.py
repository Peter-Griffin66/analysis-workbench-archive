from app_paths import ROOT as APP_ROOT
import os, json, unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtWidgets import QApplication
from cleaning_ui import CleaningWindow


class CleaningUIContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_run_then_filter_keeps_export_scope(self):
        w = CleaningWindow(json.loads((APP_ROOT / "demo_data.json").read_text(encoding="utf-8")))
        self.assertTrue(hasattr(w, "export_button"), "A clear export action must exist")
        self.assertFalse(w.export_button.isEnabled())
        w.run_cleaning()
        self.assertTrue(w.export_button.isEnabled())
        self.assertEqual(len(w.result["records"]), 17)
        w.filters.setCurrentRow(2)
        self.assertEqual(len(w.result["records"]), 17)
        self.assertLess(w.records_table.rowCount(), 17)
        self.assertIn("17", w.export_scope.text())
        w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
