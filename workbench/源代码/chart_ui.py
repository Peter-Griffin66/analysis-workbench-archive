from app_paths import ROOT as APP_ROOT, load_data

"""Source-backed native chart workbench, styled from local Meiya help references."""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
from collections import Counter
import json
from PySide6.QtCore import Qt, QDate, QSize, QRectF, QUrl
from PySide6.QtGui import QFont, QPainter, QDesktopServices
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QComboBox,
    QDateEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QFrame,
    QDialog,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QTextBrowser,
    QApplication,
)
import theme
from chart_model import select_rows, build_view, measure
from chart_canvas import ChartCanvas, fmt
from chart_export import export_data

HERE = APP_ROOT
ANALYSES = [
    ("trend", "趋势概览", "按日 / 周 / 月观察呼入呼出、收支变化"),
    ("ranking", "主要往来对象", "比较对手与方向，保留长尾数据"),
    ("composition", "方向构成", "查看呼入呼出 / 收支所占比例"),
    ("heat", "时段规律", "星期 × 小时，寻找活跃时段"),
    ("scatter", "记录分布", "逐条观察时间与时长 / 金额"),
    ("flow", "净资金流向", "按对手净额绘制桑基流向"),
]
STYLES = {
    "trend": [("分组柱状图", "bar"), ("折线图", "line"), ("面积图", "area")],
    "ranking": [("横向条形图", "horizontal")],
    "composition": [("环形图", "donut"), ("饼图", "pie")],
    "heat": [("热力图", "heat")],
    "scatter": [("散点图", "scatter")],
    "flow": [("桑基图", "sankey")],
}
EXTRA = """
QComboBox,QDateEdit,QLineEdit{background:white;border:1px solid #d9e4ee;border-radius:4px;padding:6px 9px;min-height:22px;}
QComboBox::drop-down{border:0;width:22px;} QComboBox QAbstractItemView{background:white;selection-background-color:#e3f3ff;selection-color:#243c51;min-width:130px;}
QLabel#cardvalue{font-size:27px;font-weight:600;background:transparent;color:#213c53;}
QFrame#card,QFrame#chartpanel,QFrame#detailpanel{background:white;border:1px solid #dfe7ee;border-radius:6px;}
QWidget#sidebar QPushButton{border:0;background:transparent;border-radius:4px;padding:14px 13px;font-size:14px;}
QWidget#sidebar QPushButton:checked{background:#176796;color:white;border-left:3px solid #31b8f3;}
QWidget#sidebar QPushButton:hover{background:#294b65;}
QPushButton#export{background:#178f7b;color:white;border-color:#178f7b;padding:8px 18px;font-weight:600;}
QPushButton#export:hover{background:#087b68;}
QLabel#overline{font-size:11px;color:#879dad;background:transparent;}
"""


def lbl(text="", name="", wrap=False):
    q = QLabel(text)
    q.setTextFormat(Qt.PlainText)  # chart selections and file names come from Excel data
    q.setObjectName(name)
    q.setWordWrap(wrap)
    return q


def btn(text, callback, name=""):
    q = QPushButton(text)
    q.setObjectName(name)
    q.clicked.connect(callback)
    return q


def combo(items):
    q = QComboBox()
    for name, data in items:
        q.addItem(name, data)
    return q


class ChartExportDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("导出图表与统计数据")
        self.resize(680, 410)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(15)
        layout.addWidget(lbl("导出当前分析结果", "heading"))
        layout.addWidget(lbl("保留当前人物、日期、统计指标和图形选择。", "muted"))
        self.format = combo(
            [
                ("PNG 图片 · 当前图表", "png"),
                ("SVG 矢量图 · 可缩放编辑", "svg"),
                ("CSV 数据包 · 统计 + 来源明细 + 口径", "zip"),
            ]
        )
        layout.addWidget(self.format)
        self.description = lbl("", wrap=True)
        layout.addWidget(self.description)
        row = QHBoxLayout()
        self.path = QLineEdit()
        row.addWidget(self.path, 1)
        row.addWidget(btn("选择位置…", self.choose))
        layout.addLayout(row)
        self.feedback = lbl("", "muted", True)
        layout.addWidget(self.feedback)
        layout.addStretch()
        bottom = QHBoxLayout()
        self.open = btn("打开所在文件夹", self.open_folder)
        self.open.setEnabled(False)
        bottom.addWidget(self.open)
        bottom.addStretch()
        bottom.addWidget(btn("关闭", self.close))
        self.run = btn("开始导出", self.export, "export")
        bottom.addWidget(self.run)
        layout.addLayout(bottom)
        self.format.currentIndexChanged.connect(self.format_changed)
        self.path.textChanged.connect(self.reset)
        self.last = None
        self.format_changed()

    def reset(self):
        self.feedback.clear()
        self.open.setEnabled(False)
        self.last = None

    def format_changed(self):
        f = self.format.currentData()
        self.path.setText(
            str(
                HERE
                / "图表导出"
                / f"{self.owner.analysis}_{self.owner.style.currentData()}_{datetime.now():%Y%m%d_%H%M%S_%f}.{f}"
            )
        )
        self.description.setText(
            f"当前图表：{self.owner.canvas.title}\n导出明细：{len(self.owner.detail_rows):,} 条；统计表：当前整张图的分组结果。"
            if f == "zip"
            else "仅导出图表区域，包含标题、筛选条件、单位及图例；页面截图可从工作台右上角保存。"
        )

    def choose(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "选择导出位置",
            self.path.text(),
            f"{self.format.currentData().upper()} (*.{self.format.currentData()})",
        )
        if path:
            self.path.setText(path)

    def export(self):
        try:
            self.last = self.owner.save_artifact(Path(self.path.text()), self.format.currentData())
            self.feedback.setText(f"已导出：{self.last}\n文件大小：{self.last.stat().st_size:,} 字节")
            self.open.setEnabled(True)
        except Exception as e:
            self.feedback.setText("导出失败：" + str(e))
            self.open.setEnabled(False)

    def open_folder(self):
        if self.last:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last.parent)))


class ChartPanel(QWidget):
    """Chart workspace body. Embedded in the main window (driven by the global filter bar) or wrapped
    by ``ChartWindow`` for the stand-alone ``--charts`` entry point."""

    def __init__(self, records=None, embedded=False, on_raw=None):
        super().__init__()
        self.setStyleSheet(EXTRA)
        self.embedded = embedded
        self.on_raw = on_raw
        self.guard = True
        self.analysis = "trend"
        self.rows = []
        self.detail_rows = []
        self.selected_label = "全部来源记录"
        self.windows = []
        if records is None:
            path = HERE / "chart_data.json"
            if not path.exists():
                from prepare_charts import prepare

                prepare()
            self.data = load_data("chart_data.json")
            records = self.data["records"]
        self.records = records
        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(180 if embedded else 205)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 18, 12, 16)
        sl.setSpacing(6)
        sl.addWidget(lbl("统计图表", "overline"))
        sl.addSpacing(6)
        self.nav = {}
        for index, (key, title, desc) in enumerate(ANALYSES, 1):
            b = btn(f"{index:02}   {title}", lambda checked=False, k=key: self.change_analysis(k))
            b.setCheckable(True)
            b.setToolTip(desc)
            self.nav[key] = b
            sl.addWidget(b)
        sl.addStretch()
        self.source_note = lbl("", "overline", True)
        sl.addWidget(self.source_note)
        sl.addWidget(btn("图表与口径说明", self.about))
        body.addWidget(side)
        self.sidebar = side
        main = QWidget()
        ml = QVBoxLayout(main)
        self.main_layout = ml
        ml.setContentsMargins(18, 12, 18, 10)
        ml.setSpacing(8)
        body.addWidget(main, 1)
        title_row = QHBoxLayout()
        self.heading = lbl("通联趋势概览", "heading")
        title_row.addWidget(self.heading)
        title_row.addStretch()
        title_row.addWidget(lbl("来源可追溯", "muted"))
        title_row.addWidget(btn("导出图表 / 数据…", self.show_export, "export"))
        ml.addLayout(title_row)
        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.person_label = lbl("人物")
        filters.addWidget(self.person_label)
        people = sorted({r["owner"] for r in self.records})
        self.person = combo([("全部人物 · 来源统计", "")] + [(n, n) for n in people])
        idx = self.person.findData("沈海辰")
        self.person.setCurrentIndex(idx if idx >= 0 else (1 if people else 0))
        self.person.setMinimumWidth(130)
        filters.addWidget(self.person)
        self.kind = combo([("通信话单", "calls"), ("资金账单", "funds")])
        filters.addWidget(self.kind)
        self.start = QDateEdit(QDate(2016, 1, 1))
        self.end = QDateEdit(QDate(2018, 7, 31))
        for q in [self.start, self.end]:
            q.setCalendarPopup(True)
            q.setDisplayFormat("yyyy-MM-dd")
            q.setMinimumWidth(120)
        self.to_label = lbl("至", "muted")
        filters.addWidget(self.start)
        filters.addWidget(self.to_label)
        filters.addWidget(self.end)
        self.currency = combo([("人民币 CNY", "CNY"), ("币种缺失", "")])
        self.currency.setEnabled(False)
        filters.addWidget(self.currency)
        self.reset_button = btn("重置", self.reset)
        filters.addWidget(self.reset_button)
        filters.addStretch()
        ml.addLayout(filters)
        for w in (self.person_label, self.person, self.start, self.to_label, self.end, self.reset_button):
            w.setVisible(not embedded)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.cards = []
        for title in ["来源记录", "呼入记录", "呼出记录", "待核对记录"]:
            card = QFrame()
            card.setObjectName("card")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(14, 7, 14, 7)
            layout.setSpacing(0)
            cap = lbl(title, "muted")
            value = lbl("—", "cardvalue")
            layout.addWidget(cap)
            layout.addWidget(value)
            cards.addWidget(card, 1)
            self.cards.append((cap, value))
        ml.addLayout(cards)
        controls = QHBoxLayout()
        controls.addWidget(lbl("图表样式", "muted"))
        self.style = combo([])
        controls.addWidget(self.style)
        controls.addSpacing(12)
        controls.addWidget(lbl("统计指标", "muted"))
        self.metric_box = combo([])
        controls.addWidget(self.metric_box)
        controls.addSpacing(12)
        self.grain_label = lbl("时间粒度", "muted")
        controls.addWidget(self.grain_label)
        self.grain = combo([("按月", "month"), ("按周", "week"), ("按日", "day")])
        controls.addWidget(self.grain)
        controls.addSpacing(12)
        controls.addWidget(lbl("对象排名", "muted"))
        self.top = combo([("前 5 名", 5), ("前 8 名", 8), ("前 10 名", 10)])
        controls.addWidget(self.top)
        controls.addStretch()
        self.scope_note = lbl("", "muted")
        controls.addWidget(self.scope_note)
        ml.addLayout(controls)
        self.split = QSplitter(Qt.Vertical)
        self.split.setHandleWidth(7)
        ml.addWidget(self.split, 1)
        chart_panel = QFrame()
        chart_panel.setObjectName("chartpanel")
        cp = QHBoxLayout(chart_panel)
        cp.setContentsMargins(1, 1, 1, 1)
        cp.setSpacing(0)
        self.canvas = ChartCanvas()
        cp.addWidget(self.canvas, 1)
        self.canvas.picked.connect(self.choose_ids)
        insights = QWidget()
        insights.setFixedWidth(214)
        il = QVBoxLayout(insights)
        il.setContentsMargins(17, 19, 16, 14)
        il.setSpacing(14)
        il.addWidget(lbl("当前分析说明", "heading"))
        self.insight = QTextBrowser()
        self.insight.setStyleSheet("QTextBrowser{background:transparent;border:0;font-size:12px;}")
        il.addWidget(self.insight, 1)
        cp.addWidget(insights)
        self.split.addWidget(chart_panel)
        detail = QFrame()
        detail.setObjectName("detailpanel")
        dl = QVBoxLayout(detail)
        dl.setContentsMargins(12, 8, 12, 8)
        dl.setSpacing(7)
        dr = QHBoxLayout()
        self.detail_label = lbl("来源明细", "heading")
        dr.addWidget(self.detail_label)
        dr.addStretch()
        self.selection = lbl("全部来源记录", "muted")
        dr.addWidget(self.selection)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索明细…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(200)
        self.search.textChanged.connect(self.filter_table)
        dr.addWidget(self.search)
        dr.addWidget(btn("清除图形选择", self.clear_selection))
        dr.addWidget(btn("查看原始字段", self.show_raw))
        dl.addLayout(dr)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "时间",
                "人物 / 文件标签",
                "方向",
                "对手名称 / 标识",
                "时长 / 金额",
                "来源文件",
                "原始行",
                "核对提示",
            ]
        )
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(27)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(120)
        for i, width in enumerate([160, 100, 110, 215, 140, 180, 60, 155]):
            self.table.setColumnWidth(i, width)
        self.table.itemDoubleClicked.connect(lambda _: self.show_raw())
        dl.addWidget(self.table, 1)
        self.split.addWidget(detail)
        self.split.setSizes([470, 235])
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 1)
        self.foot = lbl("", "muted")
        ml.addWidget(self.foot)
        self.person.currentIndexChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.kind_changed)
        self.currency.currentIndexChanged.connect(self.refresh)
        self.start.dateChanged.connect(self.refresh)
        self.end.dateChanged.connect(self.refresh)
        for w in (self.style, self.metric_box, self.top, self.grain):
            w.currentIndexChanged.connect(self.refresh)
        self.guard = False
        self.change_analysis("trend")

    def set_records(self, records):
        self.records = records
        self.refresh()

    def apply_scope(self, person, start, end):
        """Driven by the main window's global filter bar."""
        self.guard = True
        idx = self.person.findData(person or "")
        if idx < 0 and person:
            self.person.addItem(person, person)
            idx = self.person.count() - 1
        self.person.setCurrentIndex(max(idx, 0))
        self.start.setDate(QDate.fromString(start, "yyyy-MM-dd"))
        self.end.setDate(QDate.fromString(end, "yyyy-MM-dd"))
        self.guard = False
        self.refresh()

    def reset(self):
        self.guard = True
        self.person.setCurrentIndex(self.person.findData("沈海辰"))
        self.start.setDate(QDate(2016, 1, 1))
        self.end.setDate(QDate(2018, 7, 31))
        self.currency.setCurrentIndex(0)
        self.guard = False
        self.refresh()

    def kind_changed(self):
        if self.guard:
            return
        self.currency.setEnabled(self.kind.currentData() == "funds")
        self.configure_metrics()
        self.refresh()

    def configure_metrics(self):
        previous = self.metric_box.currentData()
        self.metric_box.blockSignals(True)
        self.metric_box.clear()
        funds = self.kind.currentData() == "funds"
        options = (
            [("来源条数", "count"), ("交易金额（元）", "amount")]
            if funds
            else [("来源条数", "count"), ("通话时长（分钟）", "duration")]
        )
        if self.analysis in ("scatter", "flow"):
            options = options[1:]
        for t, d in options:
            self.metric_box.addItem(t, d)
        idx = self.metric_box.findData(previous)
        self.metric_box.setCurrentIndex(idx if idx >= 0 else 0)
        self.metric_box.blockSignals(False)

    def change_analysis(self, key):
        self.guard = True
        self.analysis = key
        if key == "flow":
            self.kind.setCurrentIndex(1)
            self.currency.setEnabled(True)
        self.style.clear()
        for t, d in STYLES[key]:
            self.style.addItem(t, d)
        self.configure_metrics()
        self.top.setEnabled(key in ("ranking", "flow"))
        self.grain.setVisible(key == "trend")
        self.grain_label.setVisible(key == "trend")
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.guard = False
        self.refresh()

    def scope(self):
        return dict(
            person=self.person.currentData(),
            kind=self.kind.currentData(),
            start=self.start.date().toString("yyyy-MM-dd"),
            end=self.end.date().toString("yyyy-MM-dd"),
            currency=self.currency.currentData(),
            metric=self.metric_box.currentData(),
            style=self.style.currentData(),
            top_n=self.top.currentData(),
            granularity=self.grain.currentData(),
            selected=self.selected_label,
        )

    def refresh(self):
        if self.guard:
            return
        s = self.scope()
        self.rows = select_rows(self.records, s["person"], s["kind"], s["start"], s["end"], s["currency"])
        self.view = build_view(self.rows, self.analysis, s["metric"], s["top_n"], s["granularity"])
        self.selected_label = "全部来源记录"
        funds = s["kind"] == "funds"
        label = dict((k, t) for k, t, d in ANALYSES)[self.analysis]
        title = ("资金" if funds else "通联") + " · " + label
        self.heading.setText(title)
        person = s["person"] or "全部人物"
        context = f"{person}  |  {s['start']} — {s['end']}  |  {self.metric_box.currentText()}" + (
            "  |  " + (s["currency"] or "币种缺失") if funds else ""
        )
        empty = (
            "净资金流向需要选择单个人物"
            if self.analysis == "flow" and not s["person"]
            else "开始日期不能晚于结束日期" if s["start"] > s["end"] else ""
        )
        self.canvas.set_view(self.view, s["style"], title, context, person, empty)
        incoming = sum(r["direction"] == "in" for r in self.rows)
        outgoing = sum(r["direction"] == "out" for r in self.rows)
        unknown = len(self.rows) - incoming - outgoing
        values = [len(self.rows), incoming, outgoing, sum(bool(r["issues"]) for r in self.rows)]
        labels = [
            "来源记录 / 条",
            "转入记录 / 条" if funds else "呼入记录 / 条",
            "转出记录 / 条" if funds else "呼出记录 / 条",
            "待核对记录 / 条",
        ]
        for (cap, val), t, n in zip(self.cards, labels, values):
            cap.setText(t)
            val.setText(f"{n:,}")
        self.scope_note.setText(f"已筛选 {len(self.rows):,} 条 · 图表排除 {self.view['excluded']:,} 条")
        explanation = dict((k, d) for k, t, d in ANALYSES)[self.analysis]
        toptext = (
            f"前 {s['top_n']} 名 + 其余合计"
            if self.analysis in ("ranking", "flow")
            else "零值时段保留；无数据的系列不画" if self.analysis == "trend" else "单击图形筛选明细"
        )
        issues = Counter(x for r in self.rows for x in r["issues"])
        issuehtml = (
            "<br>".join(f"{k} <b>{n}</b>" for k, n in issues.most_common(4)) or "当前记录无格式核对提示"
        )
        total_label = "有效指标合计" if self.analysis != "flow" else "选中来源的有效金额合计"
        extra = ""
        if self.analysis == "flow":
            un = [
                (i["label"], i["value"], side)
                for side in ("in", "out")
                for i in self.view.get("unattributed_" + side, [])
            ]
            if un:
                extra = (
                    "<b>无对手账号的记录</b><br>"
                    + "<br>".join(
                        f"{l}（{'转入' if side == 'in' else '转出'}）{fmt(v)} 元" for l, v, side in un
                    )
                    + "<br>灰色表示，不计入净额。<hr>"
                )
        self.insight.setHtml(
            f'<div style="color:#50677d;line-height:1.6"><b style="color:#243e54">{explanation}</b>'
            f'<p style="color:#257de0;font-size:21px">{fmt(self.view["total"])} <span style="font-size:12px">{self.view["unit"]}</span></p>'
            f"{total_label}<hr><b>展示范围</b><br>{toptext}<br>未知方向 {unknown} 条<br>图表排除 {self.view['excluded']} 条<hr>{extra}"
            f"<b>数据核对</b><br>{issuehtml}<hr>"
            + (
                "净额按对手标识计算；方向不明、负金额及无效金额不参与。流入与流出不保证相等；不代表账户余额或多跳资金路径（多跳请用“资金追踪”）。"
                if self.analysis == "flow"
                else "以原表每条记录为单位。图形明细保留文件名、行号及核对提示。"
            )
            + "</div>"
        )
        self.foot.setText(
            "人物按文件标签归组，未验证身份；统计来源行，未合并双边记录。金额分币种；时间无效的记录不进入时间图。"
        )
        self.source_note.setText(
            f"{len({r['path'] for r in self.records})} 份源表\n{len(self.records):,} 条来源记录"
        )
        self.clear_selection()

    def fill_table(self, rows):
        self.detail_rows = sorted(rows, key=lambda r: (r["time"], r["file"], r["row"]))
        self.table.setRowCount(len(rows))
        funds = self.kind.currentData() == "funds"
        for i, r in enumerate(self.detail_rows):
            number = (
                (
                    f"{Decimal(r['amount']):,.2f} {r['currency'] or '币种缺失'}"
                    if r["amount"] is not None
                    else "金额待核"
                )
                if funds
                else (str(r["duration"]) + " 秒" if r["duration"] is not None else "时长待核")
            )
            vals = [
                r["time"],
                r["owner"],
                r["raw_direction"] or "方向待核",
                (r["peer_name"] + " / " if r["peer_name"] else "")
                + (r["peer_id"] or r.get("category") or "对手缺失"),
                number,
                r["file"],
                str(r["row"]),
                "；".join(r["issues"]) or "—",
            ]
            for j, t in enumerate(vals):
                item = QTableWidgetItem(t)
                item.setToolTip(theme.tip(t))
                self.table.setItem(i, j, item)
        self.detail_label.setText(f"来源明细  /  {len(rows):,} 条")
        self.filter_table(self.search.text())

    def filter_table(self, text):
        text = (text or "").strip().lower()
        for i in range(self.table.rowCount()):
            hit = not text or any(
                text in (self.table.item(i, j).text().lower() if self.table.item(i, j) else "")
                for j in range(self.table.columnCount())
            )
            self.table.setRowHidden(i, not hit)

    def choose_ids(self, ids, title):
        wanted = set(ids)
        self.selected_label = title
        self.selection.setText(title)
        self.fill_table([r for r in self.rows if r["id"] in wanted])

    def clear_selection(self):
        self.selected_label = "全部来源记录"
        self.selection.setText(self.selected_label)
        self.canvas.selected = set()
        self.canvas.update()
        self.fill_table(self.rows)

    def show_raw(self):
        i = self.table.currentRow()
        if i < 0 and self.detail_rows:
            i = 0
        if i < 0:
            return
        r = self.detail_rows[i]
        if self.on_raw:
            self.on_raw(r)
            return
        d = QDialog(self)
        d.setWindowTitle("原始字段与来源定位")
        d.resize(800, 650)
        layout = QVBoxLayout(d)
        layout.addWidget(lbl(f"{r['file']} · {r['sheet']} · 第 {r['row']} 行", "heading"))
        text = QTextBrowser()
        text.setPlainText(
            "\n".join(f"{c['cell']}  {k}：{c['value']}" for k, c in r["raw"].items())
            + f"\n\n源文件：{r['path']}\nSHA256：{r['sha256']}"
        )
        layout.addWidget(text)
        layout.addWidget(btn("关闭", d.close))
        d.show()
        self.windows.append(d)

    def show_export(self):
        if self.canvas.empty_message:
            QMessageBox.information(self, "无法导出", self.canvas.empty_message)
            return
        d = ChartExportDialog(self)
        self.windows.append(d)
        d.show()

    def save_artifact(self, path, format):
        path = Path(path)
        if path.suffix.lower() != "." + format:
            path = path.with_suffix("." + format)
        if path.exists():
            raise FileExistsError("目标文件已存在，请更换名称")
        path.parent.mkdir(parents=True, exist_ok=True)
        if format == "zip":
            return export_data(self.view, self.detail_rows, self.scope(), path)
        if format == "png":
            if not self.canvas.grab().save(str(path), "PNG"):
                raise OSError("图片保存失败")
        elif format == "svg":
            gen = QSvgGenerator()
            gen.setFileName(str(path))
            gen.setSize(self.canvas.size())
            gen.setViewBox(self.canvas.rect())
            gen.setTitle(self.canvas.title)
            gen.setDescription(self.canvas.context)
            p = QPainter(gen)
            self.canvas.draw(p, self.canvas.width(), self.canvas.height())
            p.end()
        else:
            raise ValueError("不支持的导出格式")
        return path

    def about(self):
        QMessageBox.information(
            self,
            "图表来源与统计口径",
            "样式参照美亚帮助章节：\n11.2.1 话单智能分析：趋势柱图、对象排名、方向饼图；\n11.2.2 账单智能分析：收支统计、净额桑基；\n"
            "11.10.2 频率分析：柱状、折线、饼、散点切换；\n11.12.2 资金特征：环状图、导出图片。\n\n"
            "星期 × 小时热力图为本工作台扩展。\n颜色：转入/呼入＝青绿，转出/呼出＝蓝，方向待核＝灰；没有数据的系列不画。\n"
            "来源行不自动去重；图中姓名不代表身份已核实；无效金额、负金额不参与金额统计；无对手账号的现金、费用等以灰色单列，不计入净额。",
        )


class ChartWindow(QMainWindow):
    """Stand-alone chart window (``--charts``). All chart state lives on ``self.panel``."""

    def __init__(self, records=None):
        super().__init__()
        self.setWindowTitle("通联资金分析工作台 · 统计图表")
        self.resize(1680, 980)
        self.setMinimumSize(1250, 810)
        self.windows = []
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = QWidget()
        header.setObjectName("header")
        header.setFixedHeight(56)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(24, 0, 20, 0)
        hl.addWidget(lbl("通联资金分析工作台 · 统计图表", "brand"))
        hl.addStretch()
        hl.addWidget(btn("打开完整工作台", self.open_main))
        hl.addWidget(btn("保存页面截图", self.capture))
        outer.addWidget(header)
        self.panel = ChartPanel(records)
        outer.addWidget(self.panel, 1)
        # QMainWindow.style() would shadow the panel's chart-style combo box for Python callers
        self.style = self.panel.style

    def __getattr__(self, name):
        panel = self.__dict__.get("panel")
        if panel is None:
            raise AttributeError(name)
        return getattr(panel, name)

    def capture(self):
        path = HERE / "图表截图" / f"{self.panel.analysis}_{self.panel.style.currentData()}.png"
        path.parent.mkdir(exist_ok=True)
        self.grab().save(str(path))
        self.statusBar().showMessage("页面截图已保存：" + str(path), 15000)
        return path

    def open_main(self):
        from main_window import MainWindow

        w = MainWindow()
        self.windows.append(w)
        w.showMaximized()
