from app_paths import ROOT as APP_ROOT, load_data

"""Native cleaning review and explicit, real export workflow."""
import html, json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QSplitter,
    QListWidget,
    QTextBrowser,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QDialog,
    QComboBox,
    QLineEdit,
    QFileDialog,
)
from cleaning_model import clean_batch, display
from cleaning_export import export_bundle

HERE = APP_ROOT
STYLE = """
QWidget#cleanHeader{background:#05a8e8;} QWidget#cleanHeader QLabel{color:white;background:transparent;}
QLabel#cleanBrand{font-size:21px;font-weight:600;} QLabel#cleanSub{font-size:12px;}
QPushButton#export{background:#148b78;color:white;border:0;padding:10px 22px;font-size:15px;font-weight:600;}
QPushButton#export:disabled{background:#b0c6c1;color:#edf3f1;}
QPushButton#run{background:#128dde;color:white;border:0;padding:10px 20px;font-size:15px;}
QWidget#metric{background:white;border:1px solid #dce5ed;border-radius:5px;}
QLabel#metricValue{font-size:27px;font-weight:600;color:#263b50;background:transparent;}
QLabel#metricName{font-size:12px;color:#71869a;background:transparent;}
QLabel#steps{background:#eaf4fb;color:#397a9f;padding:11px 18px;}
QLabel#success{background:#e6f5ee;color:#176d50;padding:10px;border-radius:4px;}
QLineEdit,QComboBox{background:white;border:1px solid #cbdbe8;padding:8px;}
QPushButton:disabled{color:#a1aeb9;background:#e9eef3;}
"""


def lab(text, name=""):
    w = QLabel(text)
    w.setObjectName(name)
    return w


def btn(text, fn, name=""):
    w = QPushButton(text)
    w.setObjectName(name)
    w.clicked.connect(fn)
    return w


def grid(headers):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.verticalHeader().hide()
    w.setAlternatingRowColors(True)
    w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setSelectionMode(QAbstractItemView.SingleSelection)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    w.horizontalHeader().setStretchLastSection(True)
    w.verticalHeader().setDefaultSectionSize(33)
    return w


def populate(table, rows):
    table.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            text = display(value) if value not in (None, "") else "—"
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            table.setItem(i, j, item)


class ExportWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, result, path, format):
        super().__init__()
        self.result = result
        self.path = path
        self.format = format

    def run(self):
        try:
            self.completed.emit(export_bundle(self.result, self.path, self.format))
        except Exception as e:
            self.failed.emit(str(e))


class ExportDialog(QDialog):
    def __init__(self, result, parent):
        super().__init__(parent)
        self.result = result
        self.worker = None
        self.last_path = None
        self.setWindowTitle("导出清洗结果")
        self.resize(790, 590)
        self.setMinimumWidth(660)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(lab("导出清洗结果", "heading"))
        s = result["summary"]
        scope = lab(
            f"导出范围：完整样本批次 · {s['records']} 条来源记录\n包含 {s['issue_records']} 条待核对记录；不受页面筛选影响。",
            "notice",
        )
        scope.setWordWrap(True)
        layout.addWidget(scope)
        layout.addWidget(lab("包含内容"))
        contents = lab(
            "✓ 清洗记录：标准时间、时长、金额、账号与来源\n✓ 待核对问题：冲突、缺失及处理依据\n✓ 处理日志：字段清洗前后与转换规则\n✓ 原始字段：单元格、原始类型与源文件\n✓ 导出说明：规则版本、范围和统计口径"
        )
        contents.setStyleSheet("background:white;padding:12px;line-height:1.7;")
        layout.addWidget(contents)
        row = QHBoxLayout()
        row.addWidget(lab("导出格式"))
        self.format = QComboBox()
        self.format.addItems(["Excel 工作簿（.xlsx）", "CSV 数据包（.zip，含 5 张表）"])
        row.addWidget(self.format, 1)
        layout.addLayout(row)
        layout.addWidget(lab("保存文件"))
        self.path = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(self.path, 1)
        self.browse_button = btn("选择位置…", self.browse)
        row.addWidget(self.browse_button)
        layout.addLayout(row)
        self.set_default_path()
        self.format.currentIndexChanged.connect(self.set_default_path)
        self.feedback = lab("账号按文本保护；冲突和空值原样保留。", "muted")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        layout.addStretch()
        row = QHBoxLayout()
        self.open_file = btn("打开导出文件", lambda: self.open_result(False))
        self.open_folder = btn("打开所在文件夹", lambda: self.open_result(True))
        self.open_file.hide()
        self.open_folder.hide()
        row.addWidget(self.open_file)
        row.addWidget(self.open_folder)
        row.addStretch()
        self.capture_button = btn("保存页面截图", self.capture)
        row.addWidget(self.capture_button)
        self.close_button = btn("关闭", self.reject)
        row.addWidget(self.close_button)
        self.save_button = btn("开始导出", self.start_export, "export")
        row.addWidget(self.save_button)
        layout.addLayout(row)

    def set_default_path(self, *_):
        stamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S_%f")
        ext = "xlsx" if self.format.currentIndex() == 0 else "zip"
        self.path.setText(
            str(HERE / "导出结果" / f"清洗结果_{self.result['summary']['records']}条_{stamp}.{ext}")
        )

    def browse(self):
        ext = "Excel 工作簿 (*.xlsx)" if self.format.currentIndex() == 0 else "CSV 数据包 (*.zip)"
        path, _ = QFileDialog.getSaveFileName(self, "选择导出文件", self.path.text(), ext)
        if path:
            self.path.setText(path)

    def start_export(self):
        target = Path(self.path.text().strip())
        if not target.is_absolute():
            self.feedback.setText("请填写完整的保存文件路径。")
            return
        if target.exists():
            self.feedback.setText("该文件已存在，请改用新的文件名。")
            return
        self.save_button.setEnabled(False)
        self.format.setEnabled(False)
        self.path.setEnabled(False)
        self.browse_button.setEnabled(False)
        self.close_button.setEnabled(False)
        self.feedback.setText("正在导出，请稍候…")
        self.worker = ExportWorker(self.result, target, "xlsx" if self.format.currentIndex() == 0 else "csv")
        self.worker.completed.connect(self.export_done)
        self.worker.failed.connect(self.export_failed)
        self.worker.finished.connect(self.finish_work)
        self.worker.start()

    def export_done(self, info):
        self.last_path = Path(info["path"])
        self.feedback.setObjectName("success")
        self.feedback.setStyleSheet("background:#e6f5ee;color:#176d50;padding:10px;")
        self.feedback.setText(
            f"导出成功 · {info['records']} 条记录 / {info['sheets']} 张表 / {info['bytes']/1024:.1f} KB\n{info['path']}"
        )
        self.open_file.show()
        self.open_folder.show()
        self.save_button.setText("再次导出")
        self.parent().export_completed(info)

    def export_failed(self, message):
        self.feedback.setStyleSheet("color:#b34d30;")
        self.feedback.setText("导出失败：" + message)

    def finish_work(self):
        for w in [self.save_button, self.format, self.path, self.browse_button, self.close_button]:
            w.setEnabled(True)

    def open_result(self, folder):
        if self.last_path:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(self.last_path.parent if folder else self.last_path))
            )

    def capture(self):
        out = HERE / "运行截图"
        out.mkdir(exist_ok=True)
        self.grab().save(
            str(out / ("cleaning-export-success.png" if self.last_path else "cleaning-export-options.png"))
        )

    def reject(self):
        if self.worker and self.worker.isRunning():
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)


class CleaningWindow(QMainWindow):
    def __init__(self, data):
        super().__init__()
        self.data = data
        self.result = None
        self.last_export = None
        self.display_changes = []
        self.display_issues = []
        self.display_records = []
        self.setWindowTitle("通联资金分析工作台 · 数据清洗与导出")
        self.resize(1600, 960)
        self.setMinimumSize(1180, 780)
        self.setStyleSheet(STYLE)
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QWidget()
        head.setObjectName("cleanHeader")
        head.setFixedHeight(74)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(22, 9, 20, 9)
        title = QVBoxLayout()
        title.addWidget(lab("通联资金分析工作台  /  数据清洗", "cleanBrand"))
        title.addWidget(lab("样本批次 · 话单 + 账单 · 来源可追溯", "cleanSub"))
        hl.addLayout(title)
        hl.addStretch()
        hl.addWidget(btn("保存页面截图", self.capture))
        self.run_button = btn("执行清洗", self.run_cleaning, "run")
        hl.addWidget(self.run_button)
        self.export_button = btn("导出清洗结果…", self.show_export, "export")
        self.export_button.setEnabled(False)
        hl.addWidget(self.export_button)
        outer.addWidget(head)
        self.steps = lab(
            "01 已载入样本    →    02 执行格式标准化    →    03 核对疑点    →    04 导出清洗结果", "steps"
        )
        outer.addWidget(self.steps)
        split = QSplitter()
        outer.addWidget(split, 1)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setMinimumWidth(195)
        side.setMaximumWidth(250)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        sl.addWidget(lab("本次清洗范围"))
        n = sum(len(g["sources"]) for g in data["groups"])
        sl.addWidget(lab(f'{len(data["files"])} 个文件  /  {n} 条来源'))
        self.filters = QListWidget()
        self.filters.addItem("全部记录")
        self.filters.setCurrentRow(0)
        self.filters.currentRowChanged.connect(self.refresh_tables)
        sl.addWidget(self.filters, 1)
        sl.addWidget(lab("固定清洗规则"))
        rules = lab("时间：统一格式\n时长：统一为秒\n金额：校验分隔与精度\n号码：去除首尾空格")
        rules.setStyleSheet("color:#b9cddd;line-height:1.6;")
        sl.addWidget(rules)
        note = lab("原文件只读\n冲突保留，不自动归并\n空值保留，不推测补填")
        note.setStyleSheet("color:#c4d8e6;font-size:12px;padding-top:15px;")
        sl.addWidget(note)
        split.addWidget(side)
        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(18, 18, 18, 12)
        cl.setSpacing(12)
        metrics = QHBoxLayout()
        self.metric_labels = {}
        for key, name, val in [
            ("source", "来源记录", str(n)),
            ("changed", "已规范化记录", "—"),
            ("issues", "待核对记录", "—"),
            ("retained", "清洗后保留记录", "—"),
        ]:
            card = QWidget()
            card.setObjectName("metric")
            box = QVBoxLayout(card)
            box.setContentsMargins(15, 10, 15, 11)
            number = lab(val, "metricValue")
            box.addWidget(number)
            box.addWidget(lab(name, "metricName"))
            self.metric_labels[key] = number
            metrics.addWidget(card)
        cl.addLayout(metrics)
        self.batch_info = lab("点击“执行清洗”，查看原始字段转换结果及待核对问题。", "notice")
        self.batch_info.setWordWrap(True)
        cl.addWidget(self.batch_info)
        self.tabs = QTabWidget()
        self.changes_table = grid(["来源记录", "字段", "清洗前", "清洗后", "转换规则"])
        self.issues_table = grid(["来源记录", "问题类型", "字段", "核对说明"])
        self.records_table = grid(["来源记录", "类型", "时间", "发起方 → 接收方", "时长 / 金额", "状态"])
        self.tabs.addTab(self.changes_table, "清洗前后")
        self.tabs.addTab(self.issues_table, "待核对问题")
        self.tabs.addTab(self.records_table, "来源记录")
        cl.addWidget(self.tabs, 1)
        self.export_scope = lab(f"导出范围：完整样本批次 {n} 条来源记录（包含待核对项）", "muted")
        cl.addWidget(self.export_scope)
        self.export_status = lab("尚未导出", "muted")
        self.export_status.setWordWrap(True)
        cl.addWidget(self.export_status)
        split.addWidget(center)
        detail = QWidget()
        detail.setObjectName("panel")
        detail.setMinimumWidth(290)
        detail.setMaximumWidth(385)
        dl = QVBoxLayout(detail)
        dl.setContentsMargins(16, 18, 16, 14)
        dl.addWidget(lab("字段对照与来源", "heading"))
        self.details = QTextBrowser()
        dl.addWidget(self.details, 1)
        split.addWidget(detail)
        split.setSizes([220, 1010, 350])
        self.changes_table.itemSelectionChanged.connect(lambda: self.show_detail("changes"))
        self.issues_table.itemSelectionChanged.connect(lambda: self.show_detail("issues"))
        self.records_table.itemSelectionChanged.connect(lambda: self.show_detail("records"))
        self.tabs.currentChanged.connect(
            lambda _: self.show_detail(["changes", "issues", "records"][self.tabs.currentIndex()])
        )
        initial = []
        for g in data["groups"]:
            for i, r in enumerate(g["sources"], 1):
                raw = r["raw"]
                v = lambda *keys: next((display(raw[k]["value"]) for k in keys if k in raw), "")
                initial.append(
                    [
                        f'{g["id"]}:{i}',
                        "通信" if g["kind"] == "calls" else "资金",
                        v("通话时间", "交易时间"),
                        r["from_name"] + " → " + r["to_name"],
                        v("通话时长", "时长", "交易金额"),
                        "待执行清洗",
                    ]
                )
        populate(self.records_table, initial)
        self.tabs.setCurrentIndex(2)
        self.details.setHtml(
            "<h3>先执行清洗</h3><p>左侧为当前样本范围；原始值保持只读。</p><p>清洗后可逐字段查看原值、标准值与转换依据，并导出完整结果。</p>"
        )
        self.statusBar().showMessage("样本演示：仅选取 17 条来源记录，未全量导入。")

    def run_cleaning(self):
        self.result = clean_batch(self.data)
        s = self.result["summary"]
        self.metric_labels["changed"].setText(str(s["changed_records"]))
        self.metric_labels["issues"].setText(str(s["issue_records"]))
        self.metric_labels["retained"].setText(str(s["records"]))
        self.batch_info.setText(
            f"已完成 {s['changes']} 项字段转换；{s['issues']} 项疑点涉及 {s['issue_records']} 条来源。所有 {s['records']} 条记录均保留，未执行去重或合并。"
        )
        counts = Counter()
        for r in self.result["records"]:
            counts.update(r["issues"])
        self.filters.blockSignals(True)
        self.filters.clear()
        self.filter_names = ["全部记录", "有格式转换", "待核对记录"] + sorted(counts)
        for key in self.filter_names:
            count = (
                s["records"]
                if key == "全部记录"
                else (
                    s["changed_records"]
                    if key == "有格式转换"
                    else s["issue_records"] if key == "待核对记录" else counts[key]
                )
            )
            self.filters.addItem(f"{key}  {count}")
        self.filters.setCurrentRow(0)
        self.filters.blockSignals(False)
        self.tabs.setTabText(2, "清洗记录")
        self.export_button.setEnabled(True)
        self.run_button.setText("重新执行清洗")
        self.refresh_tables()
        self.tabs.setCurrentIndex(0)
        if self.changes_table.rowCount():
            self.changes_table.selectRow(0)
        self.statusBar().showMessage("清洗完成：可核对原始值，也可直接导出含疑点的完整批次。")

    def refresh_tables(self, *_):
        if not self.result:
            return
        key = self.filter_names[max(0, self.filters.currentRow())]
        changed = {x["record_id"] for x in self.result["changes"]}
        records = [
            r
            for r in self.result["records"]
            if key == "全部记录"
            or key == "有格式转换"
            and r["id"] in changed
            or key == "待核对记录"
            and r["issues"]
            or key in r["issues"]
        ]
        ids = {r["id"] for r in records}
        self.display_records = records
        self.display_changes = sorted(
            [c for c in self.result["changes"] if c["record_id"] in ids],
            key=lambda c: (0 if "时长" in c["field"] else 1, c["record_id"], c["field"]),
        )
        self.display_issues = [
            i
            for i in self.result["issues"]
            if i["record_id"] in ids and (key in self.filter_names[:3] or i["issue"] == key)
        ]
        for t in [self.changes_table, self.issues_table, self.records_table]:
            t.blockSignals(True)
        populate(
            self.changes_table,
            [[c[k] for k in ["record_id", "field", "before", "after", "rule"]] for c in self.display_changes],
        )
        populate(
            self.issues_table,
            [[i[k] for k in ["record_id", "issue", "field", "detail"]] for i in self.display_issues],
        )
        populate(
            self.records_table,
            [
                [
                    r["id"],
                    "通信" if r["kind"] == "calls" else "资金",
                    r["time"],
                    (r["from_name"] or "未记载") + " → " + (r["to_name"] or "未记载"),
                    (
                        (str(r["duration"]) + " 秒")
                        if r["kind"] == "calls" and r["duration"] is not None
                        else (
                            ((r["amount"] or "金额待核") + " " + (r["currency"] or "币种待核"))
                            if r["kind"] == "funds"
                            else "时长待核"
                        )
                    ),
                    r["status"],
                ]
                for r in records
            ],
        )
        for t in [self.changes_table, self.issues_table, self.records_table]:
            t.blockSignals(False)
        self.tabs.setTabText(0, f"清洗前后 · {len(self.display_changes)}")
        self.tabs.setTabText(1, f"待核对问题 · {len(self.display_issues)}")
        self.tabs.setTabText(2, f"清洗记录 · {len(records)}")
        if self.tabs.currentIndex() == 0 and self.changes_table.rowCount():
            self.changes_table.selectRow(0)
        elif self.tabs.currentIndex() == 1 and self.issues_table.rowCount():
            self.issues_table.selectRow(0)
        elif self.tabs.currentIndex() == 2 and self.records_table.rowCount():
            self.records_table.selectRow(0)
        self.show_detail(["changes", "issues", "records"][self.tabs.currentIndex()])

    def show_detail(self, kind):
        if not self.result:
            return
        table, items = {
            "changes": (self.changes_table, self.display_changes),
            "issues": (self.issues_table, self.display_issues),
            "records": (self.records_table, self.display_records),
        }[kind]
        index = table.currentRow()
        if index < 0 or index >= len(items):
            self.details.setHtml("<h3>选择一条记录</h3><p>点击表格可查看来源及转换依据。</p>")
            return
        item = items[index]
        rid = item["id"] if kind == "records" else item["record_id"]
        r = next(x for x in self.result["records"] if x["id"] == rid)
        esc = lambda x: html.escape(display(x))
        body = f'<h2>{esc(rid)} · {esc(item.get("field","来源记录"))}</h2><p>{esc(r["file"])}<br>{esc(r["sheet"])} · 第 {r["row"]} 行 · {esc(item.get("cell",""))}</p>'
        if kind == "changes":
            body += f'<hr><p>清洗前</p><h3>{esc(item["before"]) or "（空）"}</h3><p>清洗后</p><h2 style="color:#148b78">{esc(item["after"])}</h2><p>{esc(item["rule"])}</p>'
        if kind == "issues":
            body += f'<hr><h3 style="color:#b67719">{esc(item["issue"])}</h3><p>{esc(item["detail"])}</p>'
        own_issues = [i for i in self.result["issues"] if i["record_id"] == rid]
        body += "<hr><h3>此来源的待核对项</h3>" + (
            "".join(
                f'<p style="color:#a56f1d">{esc(i["issue"])}<br>{esc(i["detail"])}</p>' for i in own_issues
            )
            or "<p>未发现本规则覆盖的疑点。</p>"
        )
        body += "<hr><h3>原始字段</h3>" + "".join(
            f'<p><b>{esc(k)}</b> · {esc(v["cell"])}<br>{esc(v["value"]) or "（空）"}</p>'
            for k, v in r["raw"].items()
        )
        self.details.setHtml(
            '<div style="font-family:Microsoft YaHei UI;font-size:13px;line-height:1.6">' + body + "</div>"
        )

    def show_export(self):
        if not self.result:
            return
        if hasattr(self, "export_dialog") and self.export_dialog.isVisible():
            self.export_dialog.raise_()
            self.export_dialog.activateWindow()
            return
        self.export_dialog = ExportDialog(self.result, self)
        self.export_dialog.show()

    def export_completed(self, info):
        self.last_export = info
        self.export_status.setText(
            f"最近导出：{info['path']}  ·  {info['records']} 条 / {info['sheets']} 张表"
        )
        self.statusBar().showMessage("导出成功，文件已实际保存。")

    def capture(self):
        out = HERE / "运行截图"
        out.mkdir(exist_ok=True)
        suffix = ["changes", "issues", "records"][self.tabs.currentIndex()]
        self.grab().save(str(out / f"cleaning-{suffix}.png"))
        self.statusBar().showMessage("已保存数据清洗页面实际截图。")

    def closeEvent(self, event):
        worker = getattr(getattr(self, "export_dialog", None), "worker", None)
        if worker and worker.isRunning():
            self.statusBar().showMessage("正在导出，请完成后关闭窗口。")
            event.ignore()
        else:
            super().closeEvent(event)
