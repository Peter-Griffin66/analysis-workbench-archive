"""Smoke test for the optimized interface preview (ui_shell.py)."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import leads as L
from workspace import Workspace


class ShellPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        import ui_shell

        cls.w = ui_shell.Shell(Workspace(Path(cls.tmp.name) / "ws.sqlite"))
        cls.w.resize(1500, 900)
        cls.w.show()

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
        cls.w.ws.store.close()
        cls.tmp.cleanup()

    def test_every_tab_renders(self):
        for key in self.w.pages:
            self.w.go(key)
            self.app.processEvents()
            self.assertFalse(self.w.grab().isNull(), key)

    def test_leads_are_found_and_open(self):
        kinds = {l["kind"] for l in L.top_leads(self.w.leads, 5)}
        self.assertTrue({"cash", "fast", "device"} <= kinds)
        cash = next(l for l in self.w.leads if l["kind"] == "cash")
        self.w.open_lead(cash)
        self.assertIn("朱离", [p["chain"] for p in self.w.pages["trace"].result["paths"]][0])

    def test_joint_page_is_person_first_and_groups_unnamed_numbers(self):
        self.w.open_person("沈海辰")
        net = self.w.pages["joint"].net
        self.assertEqual(net["center"], "p:沈海辰")
        self.assertTrue(any(n["label"].startswith("未登记号码 ×") for n in net["nodes"]))

    def test_check_count_matches_everywhere(self):
        self.assertEqual(self.w.to_check, sum(bool(L.record_hints(r)) for r in self.w.ws.records))
        self.w.go("cleaning")
        self.assertEqual(self.w.pages["cleaning"].table.model.rowCount(), self.w.to_check)


if __name__ == "__main__":
    unittest.main(verbosity=2)
