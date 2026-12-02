"""Regression tests for the code-review findings fixed after the first release of the new workbench."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import openpyxl
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

import app_paths
import importer
import theme
from app_paths import ROOT
from entities import Entities
from matching import build_events
from workspace import Workspace

BANK = ROOT / "测试数据" / "账单数据"


def workbook(path, headers, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


def empty_workspace(folder):
    ws = Workspace(Path(folder) / "ws.sqlite")
    ws.store.clear()
    ws.reload()
    return ws


class DataFixes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_ids_do_not_collide_after_a_file_is_removed(self):
        ws = empty_workspace(self.dir)
        a, b, c = BANK / "杨晴（A）.xlsx", BANK / "施璐(B).xlsx", BANK / "朱离(BB1).xlsx"
        ws.import_inspections([importer.inspect(a)])
        ws.import_inspections([importer.inspect(b)])
        ws.remove_file(str(a))
        ws.import_inspections([importer.inspect(c)])
        rows = lambda p: sum(r["path"] == str(p) for r in ws.records)  # noqa: E731
        self.assertEqual((rows(b), rows(c)), (393, 223))
        self.assertEqual(len(ws.records), 393 + 223)
        ws.store.close()

    def test_transfer_between_own_accounts_is_not_paired_with_itself(self):
        base = dict(
            owner="甲",
            kind="funds",
            time="2020-01-01 10:00:00",
            amount="100.00",
            duration=None,
            currency="CNY",
            issues=[],
            notes=[],
            raw={},
            sheet="S",
        )
        out = dict(
            base, id="1-S-2:1", file="f1.xlsx", path="/f1", owner_id="C1", peer_id="C2", direction="out"
        )
        other = dict(
            base,
            id="2-S-2:1",
            file="f2.xlsx",
            path="/f2",
            owner_id="C2",
            peer_id="X9",
            direction="in",
            time="2020-05-01 10:00:00",
        )
        mirror = dict(
            base, id="2-S-3:1", file="f2.xlsx", path="/f2", owner_id="C2", peer_id="C1", direction="in"
        )
        events = build_events([out, other], Entities([out, other]))
        self.assertEqual(next(e for e in events if "1-S-2:1" in e["records"])["records"], ["1-S-2:1"])
        events = build_events([out, other, mirror], Entities([out, other, mirror]))
        pair = next(e for e in events if "1-S-2:1" in e["records"])
        self.assertEqual(sorted(pair["records"]), ["1-S-2:1", "2-S-3:1"])
        self.assertEqual(pair["status"], "双边一致")

    def test_cleaning_export_uses_the_mapping_confirmed_at_import(self):
        path = workbook(
            self.dir / "自定义表头.xlsx",
            ["发生时间", "卡号A", "对手卡号", "发生金额", "收付", "币种"],
            [["2020-03-01 09:00:00", "6200000000000001", "6200000000000002", "1,500.00", "转出", "CNY"]],
        )
        info = importer.inspect(path, [])
        info["kind"] = "funds"
        info["mapping"] = dict(
            time="发生时间",
            own_id="卡号A",
            peer_id="对手卡号",
            amount="发生金额",
            direction="收付",
            currency="币种",
        )
        ws = empty_workspace(self.dir)
        ws.import_inspections([info])
        self.assertEqual(ws.records[0]["time"], "2020-03-01 09:00:00")
        result = importer.cleaning_result(ws.records)
        row = result["records"][0]
        self.assertEqual(
            (row["time"], row["amount"], row["direction"]), ("2020-03-01 09:00:00", "1500.00", "转出")
        )
        self.assertFalse(row["issues"])
        ws.store.close()

    def test_duplicate_headers_are_kept_and_reported(self):
        path = workbook(
            self.dir / "重复表头.xlsx",
            ["交易时间", "交易金额", "摘要", "摘要"],
            [["2020-03-01 09:00:00", "1", "第一列", "第二列"]],
        )
        raw = next(importer.read_rows(path))[2]
        self.assertEqual((raw["摘要"]["value"], raw["摘要#2"]["value"]), ("第一列", "第二列"))
        self.assertEqual(importer.inspect(path, [])["duplicates"], ["摘要"])

    def test_workspace_falls_back_to_user_folder_when_bundle_is_read_only(self):
        user = self.dir / "user"
        with patch.object(app_paths, "user_data_root", return_value=user), patch.object(
            app_paths, "_is_writable", side_effect=lambda f: str(f).startswith(str(user))
        ):
            self.assertEqual(app_paths.writable_dir("工作区"), user / "工作区")
        with patch.object(app_paths, "_is_writable", return_value=False):
            with self.assertRaises(PermissionError):
                app_paths.writable_dir("工作区")


class InterfaceFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        from main_window import MainWindow

        self.w = MainWindow(Workspace(self.dir / "ws.sqlite"))
        self.warnings = []
        self.w.warn = lambda title, text: self.warnings.append((title, text))
        self.w.resize(1400, 900)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.ws.store.close()
        self.tmp.cleanup()

    def test_date_filter_widens_after_importing_newer_data(self):
        self.assertEqual(self.w.scope()["end"], "2018-07-17")
        path = workbook(
            self.dir / "新数据(X).xlsx",
            ["交易时间", "存取类型", "对方卡号", "交易金额", "本人卡号", "币种"],
            [["2019-06-30 12:00:00", "转入", "6200000000000009", "88.00", "6200000000000008", "CNY"]],
        )
        self.assertEqual(self.w.pages["import"].import_paths([path], dialog=False), 1)
        self.assertEqual(self.w.scope()["end"], "2019-06-30")
        self.w.set_person("新数据")
        self.w.go("relations")
        self.assertEqual(len(self.w.pages["relations"].events), 1)

    def test_unreadable_file_shows_a_message_and_changes_nothing(self):
        bad = self.dir / "坏文件.xlsx"
        bad.write_text("not a workbook", encoding="utf-8")
        before = len(self.w.ws.records)
        self.assertEqual(self.w.pages["import"].import_paths([bad], dialog=False), 0)
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("坏文件.xlsx", self.warnings[0][1])
        self.assertEqual(len(self.w.ws.records), before)

    def test_ctrl_f_targets_the_focused_table(self):
        from PySide6.QtGui import QShortcut

        from widgets import DataTable

        self.w.go("trace", start="c:现金存入:沈海辰")
        page = self.w.pages["trace"]
        self.assertFalse(
            any(isinstance(c, QShortcut) for t in page.findChildren(DataTable) for c in t.children())
        )
        self.w.activateWindow()
        page.paths.view.setFocus()
        self.app.processEvents()
        self.w.focus_search()
        self.app.processEvents()
        self.assertIs(QApplication.focusWidget(), page.paths.search)

    def test_csv_export_never_overwrites(self):
        from widgets import DataTable

        t = DataTable([("名称", lambda r: r)])
        t.set_rows(["=1+1", "张三"])
        target = self.dir / "out.csv"
        self.assertEqual(t.write_csv(target), 2)
        self.assertIn("'=1+1", target.read_text(encoding="utf-8-sig"))
        with self.assertRaises(FileExistsError):
            t.write_csv(target)

    def test_excel_text_is_never_rendered_as_html(self):
        from widgets import RowsModel, label

        self.assertEqual(theme.tip("<b>x</b>\ny"), "<qt>&lt;b&gt;x&lt;/b&gt;<br>y</qt>")
        self.assertEqual(label("<img src=x>").textFormat(), Qt.PlainText)
        m = RowsModel([("名称", lambda r: r)])
        m.set_rows(["<b>姓名</b>"])
        self.assertIn("&lt;b&gt;", m.data(m.index(0, 0), Qt.ToolTipRole))


if __name__ == "__main__":
    unittest.main(verbosity=2)
