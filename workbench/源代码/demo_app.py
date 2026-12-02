from app_paths import ROOT as APP_ROOT, load_data

"""Native, read-only interaction demo using a small source-backed sample. Not the production workbench."""
import sys, json, math, html, hashlib, traceback
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from decimal import Decimal
from PySide6.QtCore import Qt, QRectF, QPointF, QDateTime, Signal, QTimer
from PySide6.QtGui import QColor, QPen, QBrush, QFont, QPainter, QPainterPath, QPolygonF, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QSplitter,
    QListWidget,
    QTextBrowser,
    QGraphicsView,
    QGraphicsScene,
    QGraphicsEllipseItem,
    QGraphicsPathItem,
    QGraphicsTextItem,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QDateTimeEdit,
    QCheckBox,
    QDialog,
    QTabWidget,
    QMessageBox,
    QFrame,
)
from demo_model import DemoModel

HERE = APP_ROOT
BLUE = "#128dde"
GREEN = "#148b78"
AMBER = "#b67719"
INK = "#263b50"
MUTED = "#71869a"
STYLE = """
QWidget{font-family:"Microsoft YaHei UI";font-size:14px;color:#263b50;background:#f2f5f9;}
QMainWindow{background:#f2f5f9;} QWidget#header{background:#05a8e8;} QLabel#brand{background:transparent;color:white;font-size:20px;font-weight:600;}
QPushButton{background:white;border:1px solid #d8e3ed;border-radius:4px;padding:7px 13px;}
QPushButton:hover{background:#eaf5fd;border-color:#83c4eb;} QPushButton:checked,QPushButton#primary{background:#128dde;color:white;border-color:#128dde;}
QWidget#header QPushButton{background:transparent;border:0;color:white;padding:12px 20px;font-size:16px;}
QWidget#header QPushButton:checked{background:#008dce;border-bottom:3px solid white;}
QWidget#sidebar{background:#213449;} QWidget#sidebar QLabel{background:transparent;color:#d7e6f2;}
QWidget#sidebar QListWidget{background:#213449;border:0;color:#d7e6f2;outline:0;}
QWidget#sidebar QListWidget::item{padding:12px 16px;} QWidget#sidebar QListWidget::item:selected{background:#285675;color:white;border-left:3px solid #05a8e8;}
QWidget#sidebar QPushButton{background:#2d485f;color:#e5f1fa;border-color:#405b70;text-align:left;font-size:12px;padding:10px;}
QLabel#heading{font-size:18px;font-weight:600;background:transparent;} QLabel#muted{color:#71869a;background:transparent;font-size:12px;}
QLabel#notice{color:#92600d;background:#fff4df;padding:7px 12px;border-radius:3px;font-size:12px;}
QTextBrowser,QTableWidget,QGraphicsView,QWidget#panel{background:white;border:1px solid #dce5ed;border-radius:3px;}
QHeaderView::section{background:#f0f5f9;color:#62798e;border:0;border-bottom:1px solid #dce5ed;padding:7px;text-align:left;font-size:12px;}
QTableWidget{gridline-color:#edf1f5;selection-background-color:#e6f3fc;selection-color:#213449;alternate-background-color:#fbfcfe;}
QDateTimeEdit{background:white;border:1px solid #dce5ed;padding:6px;border-radius:3px;min-width:138px;}
QCheckBox{background:transparent;padding:4px;} QSplitter::handle{background:#e4ecf3;} QTabWidget::pane{border:1px solid #dce5ed;background:white;}
QTabBar::tab{background:#edf3f8;padding:9px 16px;} QTabBar::tab:selected{background:white;color:#128dde;border-bottom:2px solid #128dde;}
QToolTip{background:white;color:#263b50;border:1px solid #aec7da;padding:7px;}
"""


def money(value):
    return f"{Decimal(value):,.2f}"


def quantity(g):
    if g["kind"] == "calls":
        return " / ".join(str(int(x)) for x in sorted({r["duration"] for r in g["sources"]})) + " 秒"
    vals = {r["currency"] for r in g["sources"]}
    return money(g["amount"]) + (" CNY" if vals == {"CNY"} else " · 币种待核")


def stamp(v):
    return datetime.strptime(v, "%Y-%m-%d %H:%M:%S").timestamp()


def label(text, name=None):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    return w


def button(text, callback, primary=False):
    w = QPushButton(text)
    w.clicked.connect(callback)
    if primary:
        w.setObjectName("primary")
    return w


class Node(QGraphicsEllipseItem):
    def __init__(self, x, y, name, callback, center=False):
        super().__init__(-30, -30, 60, 60)
        self.setPos(x, y)
        self.name = name
        self.callback = callback
        self.setBrush(QColor("#e7f5fd"))
        self.setPen(QPen(QColor(BLUE), 3 if center else 1.5))
        self.setCursor(Qt.PointingHandCursor)
        self.initial = QGraphicsTextItem(name[0], self)
        t = self.initial
        t.setFont(QFont("Microsoft YaHei UI", 19, QFont.Bold))
        t.setDefaultTextColor(QColor(BLUE))
        t.setPos(-t.boundingRect().width() / 2, -t.boundingRect().height() / 2)
        self.caption = QGraphicsTextItem(name, self)
        cap = self.caption
        cap.setFont(QFont("Microsoft YaHei UI", 11, QFont.Bold))
        cap.setDefaultTextColor(QColor(INK))
        cap.setPos(-cap.boundingRect().width() / 2, 34)
        self.setToolTip(name + "：双击设为当前人物；名称按测试表户名组织，未验证归属")

    def mouseDoubleClickEvent(self, event):
        self.callback(self.name)
        event.accept()


class Edge(QGraphicsPathItem):
    def __init__(self, path, ids, callback, color, pending, selected=False):
        super().__init__(path)
        self.ids = ids
        self.callback = callback
        pen = QPen(QColor(color), 4 if selected else 2.4)
        pen.setStyle(Qt.DashLine if pending else Qt.SolidLine)
        self.setPen(pen)
        self.setCursor(Qt.PointingHandCursor)
        self.setZValue(-1)

    def shape(self):
        from PySide6.QtGui import QPainterPathStroker

        s = QPainterPathStroker()
        s.setWidth(18)
        return s.createStroke(self.path())

    def mousePressEvent(self, event):
        self.callback(self.ids)
        event.accept()


class Graph(QGraphicsView):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setMinimumHeight(255)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def draw(self, groups, person, selected):
        sc = self.scene()
        sc.clear()
        names = sorted({g[k] for g in groups for k in ("from", "to")})
        if not names:
            sc.addText("当前条件没有记录，请扩大时间范围或切换人物。", QFont("Microsoft YaHei UI", 13))
            self.fit()
            return
        pos = {}
        if self.owner.mode == "funds" and not person:
            ordered = [n for n in ["ATM存入事件", "沈海辰", "杨晴", "施路", "杨木木", "朱离"] if n in names]
            pos = {n: QPointF(75 + i * 175, 180 + (i % 2) * 25) for i, n in enumerate(ordered)}
        else:
            focus = person if person in names else "沈海辰" if "沈海辰" in names else names[0]
            pos[focus] = QPointF(470, 200)
            others = [n for n in names if n != focus]
            for i, n in enumerate(others):
                a = -math.pi / 2 + 2 * math.pi * i / max(1, len(others))
                pos[n] = QPointF(470 + 310 * math.cos(a), 205 + 135 * math.sin(a))
        relations = defaultdict(list)
        for g in groups:
            relations[(g["from"], g["to"], g["kind"])].append(g)
        for (a, b, kind), gg in relations.items():
            pa, pb = pos[a], pos[b]
            dx, dy = pb.x() - pa.x(), pb.y() - pa.y()
            length = math.hypot(dx, dy)
            ux, uy = dx / length, dy / length
            reverse = (b, a, kind) in relations
            off = 10 if reverse else 0
            start = QPointF(pa.x() + ux * 33 - uy * off, pa.y() + uy * 33 + ux * off)
            end = QPointF(pb.x() - ux * 36 - uy * off, pb.y() - uy * 36 + ux * off)
            path = QPainterPath(start)
            path.lineTo(end)
            color = BLUE if kind == "calls" else GREEN
            pending = any(g["issues"] for g in gg)
            ids = [g["id"] for g in gg]
            edge = Edge(path, ids, self.owner.choose_edge, color, pending, selected in ids)
            edge.setToolTip("\n".join(f"{g['time']}  {quantity(g)}  {g['status']}" for g in gg))
            sc.addItem(edge)
            tri = QPolygonF(
                [
                    end,
                    QPointF(end.x() - ux * 10 - uy * 4, end.y() - uy * 10 + ux * 4),
                    QPointF(end.x() - ux * 10 + uy * 4, end.y() - uy * 10 - ux * 4),
                ]
            )
            sc.addPolygon(tri, QPen(QColor(color)), QBrush(QColor(color)))
            if len(gg) == 1:
                g = gg[0]
                s = (
                    (g["time"][11:16] + " · " + quantity(g))
                    if kind == "calls"
                    else f"{Decimal(g['amount'])/10000:g} 万"
                    + (" · 待核对" if pending else " · 双边预览" if len(g["sources"]) > 1 else " · 单边")
                )
            else:
                s = f"{len(gg)} 组记录" + (" · 待核对" if pending else "")
            t = QGraphicsTextItem()
            t.setHtml(
                f'<span style="background:white;color:{AMBER if pending else color};font-size:14px">{html.escape(s)}</span>'
            )
            if abs(dx) < abs(dy) * 0.55:
                t.setPos((start.x() + end.x()) / 2 + 24, (start.y() + end.y()) / 2 - 10)
            else:
                t.setPos(
                    (start.x() + end.x()) / 2 - t.boundingRect().width() / 2 - uy * 18,
                    (start.y() + end.y()) / 2 - 25 + ux * 18,
                )
            t.setToolTip(edge.toolTip())
            sc.addItem(t)
        for name, p in pos.items():
            sc.addItem(Node(p.x(), p.y(), name, self.owner.set_person, name == person))
        self.fit()

    def fit(self):
        r = self.scene().itemsBoundingRect().adjusted(-40, -35, 40, 35)
        self.setSceneRect(r)
        self.fitInView(r, Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class Timeline(QWidget):
    picked = Signal(str)
    rangePicked = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(124)
        self.setMaximumHeight(165)
        self.groups = []
        self.selected = None
        self.hits = []
        self.dragstart = None
        self.dragend = None
        self.start = 0
        self.end = 1
        self.setMouseTracking(True)

    def set_data(self, groups, start, end, selected):
        self.groups = groups
        self.start = stamp(start)
        self.end = stamp(end)
        self.selected = selected
        self.update()

    def xx(self, t):
        return 76 + (stamp(t) - self.start) / max(1, self.end - self.start) * (self.width() - 104)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        p.setFont(QFont("Microsoft YaHei UI", 9))
        self.hits = []
        for i in range(5):
            x = 76 + i * (self.width() - 104) / 4
            p.setPen(QColor("#e6edf4"))
            p.drawLine(int(x), 25, int(x), self.height() - 20)
            p.setPen(QColor(MUTED))
            s = datetime.fromtimestamp(self.start + (self.end - self.start) * i / 4).strftime("%H:%M")
            p.drawText(QRectF(x - 28, 2, 56, 22), Qt.AlignCenter, s)
        for kind, y, c, cap in [("calls", 55, BLUE, "通信"), ("funds", 101, GREEN, "资金")]:
            p.setPen(QColor(c))
            p.drawText(12, y + 5, cap)
            p.setPen(QPen(QColor("#e2ecf3"), 2))
            p.drawLine(76, y, self.width() - 28, y)
        occupied = []
        for g in self.groups:
            times = [r["time"] for r in g["sources"] if self.start <= stamp(r["time"]) < self.end]
            if not times:
                continue
            x = self.xx(min(times))
            base = 55 if g["kind"] == "calls" else 101
            y = base
            if any(abs(x - ox) < 17 and abs(y - oy) < 12 for ox, oy in occupied):
                y -= 16
            occupied.append((x, y))
            color = BLUE if g["kind"] == "calls" else GREEN
            p.setPen(QPen(QColor(color), 1))
            p.drawLine(QPointF(x, base), QPointF(x, y))
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(x, y), 5, 5)
            if g["issues"] or self.selected == g["id"]:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(BLUE if self.selected == g["id"] else AMBER), 2))
                p.drawEllipse(QPointF(x, y), 9, 9)
            self.hits.append((QPointF(x, y), g["id"]))
        if self.dragstart is not None and self.dragend is not None and abs(self.dragstart - self.dragend) > 8:
            p.fillRect(
                QRectF(
                    min(self.dragstart, self.dragend),
                    25,
                    abs(self.dragstart - self.dragend),
                    self.height() - 42,
                ),
                QColor(18, 141, 222, 35),
            )

    def mousePressEvent(self, e):
        self.dragstart = e.position().x()
        self.dragend = self.dragstart

    def mouseMoveEvent(self, e):
        if self.dragstart is not None:
            self.dragend = e.position().x()
            self.update()
        else:
            point = e.position()
            hit = next(
                (gid for p, gid in self.hits if math.hypot(p.x() - point.x(), p.y() - point.y()) < 13), None
            )
            g = next((g for g in self.groups if g["id"] == hit), None)
            self.setToolTip(
                f"{g['time']}  {g['from']} → {g['to']}  {quantity(g)}"
                if g
                else "单击时间点查看来源；横向拖动可筛选时间"
            )

    def mouseReleaseEvent(self, e):
        start = self.dragstart
        end = e.position().x()
        self.dragstart = None
        self.dragend = None
        self.update()
        if start is None:
            return
        if abs(end - start) > 12:
            lo, hi = sorted((max(76, min(self.width() - 28, start)), max(76, min(self.width() - 28, end))))
            if hi - lo < 4:
                return
            conv = lambda x: datetime.fromtimestamp(
                self.start + (x - 76) / (self.width() - 104) * (self.end - self.start)
            ).strftime("%Y-%m-%d %H:%M:%S")
            self.rangePicked.emit(conv(lo), conv(hi))
        elif self.hits:
            point = e.position()
            p, gid = min(self.hits, key=lambda v: math.hypot(v[0].x() - point.x(), v[0].y() - point.y()))
            if math.hypot(p.x() - point.x(), p.y() - point.y()) < 15:
                self.picked.emit(gid)


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("通联资金分析工作台 · 测试数据交互演示")
        self.resize(1600, 960)
        self.setMinimumSize(1120, 760)
        data = load_data("demo_data.json")
        self.model = DemoModel(data)
        self.person = "沈海辰"
        self.mode = "joint"
        self.selected = "f1"
        self.edge_ids = None
        self.visible = []
        self.table_groups = []
        self.guard = False
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        header = QWidget()
        header.setObjectName("header")
        header.setFixedHeight(60)
        hl = QHBoxLayout(header)
        hl.addWidget(label("  通联资金分析工作台", "brand"))
        hl.addStretch()
        self.nav = {}
        for text, mode in [
            ("联合分析", "joint"),
            ("数据清洗", "review"),
            ("数据可视化", "charts"),
            ("资金路径", "funds"),
        ]:
            b = button(text, lambda checked=False, m=mode: self.set_mode(m))
            b.setCheckable(True)
            self.nav[mode] = b
            hl.addWidget(b)
        hl.addWidget(button("归属说明", self.identity_info))
        hl.addWidget(button("保存当前截图", self.capture))
        outer.addWidget(header)
        self.notice = label(
            "测试演示：选取 17 条来源 / 9 组匹配预览；按来源户名展示，归属未核实。原文件只读，未全量导入。",
            "notice",
        )
        outer.addWidget(self.notice)
        splitter = QSplitter()
        splitter.setHandleWidth(5)
        outer.addWidget(splitter, 1)
        side = QWidget()
        side.setObjectName("sidebar")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 16, 12, 14)
        sl.addWidget(label("分析对象 · 测试片段"))
        self.people = QListWidget()
        self.people.addItems(
            ["全部样本", "沈海辰", "赵南星", "周兰", "李三才", "杨晴", "施路", "杨木木", "朱离"]
        )
        self.people.setCurrentRow(1)
        self.people.currentTextChanged.connect(self.person_changed)
        sl.addWidget(self.people, 1)
        sl.addWidget(label("实例演示步骤"))
        for n, cap in [
            (1, "1  查看 402 万元转账"),
            (2, "2  核对 103 / 98 秒通话"),
            (3, "3  展开后续资金往来"),
        ]:
            sl.addWidget(button(cap, lambda checked=False, k=n: self.scenario(k)))
        side.setMinimumWidth(180)
        side.setMaximumWidth(260)
        splitter.addWidget(side)
        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(10, 0, 10, 0)
        cl.setSpacing(8)
        splitter.addWidget(center)
        top = QHBoxLayout()
        self.heading = label("人员联合分析 / 沈海辰", "heading")
        top.addWidget(self.heading)
        top.addStretch()
        self.calls = QCheckBox("通信图层")
        self.calls.setChecked(True)
        self.funds = QCheckBox("资金图层")
        self.funds.setChecked(True)
        for cb in [self.calls, self.funds]:
            cb.toggled.connect(self.refresh)
            top.addWidget(cb)
        cl.addLayout(top)
        filters = QHBoxLayout()
        filters.addWidget(label("时间"))
        self.start = QDateTimeEdit(QDateTime.fromString("2016-02-20 19:00:00", "yyyy-MM-dd HH:mm:ss"))
        self.end = QDateTimeEdit(QDateTime.fromString("2016-02-20 21:00:00", "yyyy-MM-dd HH:mm:ss"))
        for edit in [self.start, self.end]:
            edit.setDisplayFormat("MM-dd HH:mm:ss")
            edit.setCalendarPopup(True)
        filters.addWidget(self.start)
        filters.addWidget(label("至"))
        filters.addWidget(self.end)
        filters.addWidget(button("应用时间", self.apply_time, True))
        filters.addWidget(button("全天片段", self.whole_day))
        filters.addStretch()
        cl.addLayout(filters)
        self.summary = label("", "muted")
        cl.addWidget(self.summary)
        self.vertical = QSplitter(Qt.Vertical)
        self.graph = Graph(self)
        self.vertical.addWidget(self.graph)
        lower = QWidget()
        ll = QVBoxLayout(lower)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        lr = QHBoxLayout()
        lr.addWidget(label("事件时间轴与记录组", "heading"))
        lr.addStretch()
        lr.addWidget(button("全部关系", self.clear_edge))
        lr.addWidget(button("查看原始行", self.show_raw))
        ll.addLayout(lr)
        self.timeline = Timeline()
        self.timeline.picked.connect(self.select_group)
        self.timeline.rangePicked.connect(self.brush)
        ll.addWidget(self.timeline)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["时间", "类别", "方向", "数值", "来源", "核对状态"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(155)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self.row_selected)
        self.table.itemDoubleClicked.connect(lambda _: self.show_raw())
        ll.addWidget(self.table, 1)
        self.vertical.addWidget(lower)
        self.vertical.setSizes([420, 335])
        cl.addWidget(self.vertical, 1)
        right = QWidget()
        right.setObjectName("panel")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(13, 12, 13, 12)
        rl.addWidget(label("所选记录组 / 原始证据", "heading"))
        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(False)
        rl.addWidget(self.details, 1)
        rl.addWidget(button("展开全部原始字段", self.show_raw, True))
        right.setMinimumWidth(280)
        right.setMaximumWidth(380)
        splitter.addWidget(right)
        splitter.setSizes([210, 1030, 330])
        self.statusBar().showMessage("可点击人物、连线、时间点和明细；演示不写回原始数据。")
        self.refresh()

    def time_range(self):
        return self.start.dateTime().toString("yyyy-MM-dd HH:mm:ss"), self.end.dateTime().toString(
            "yyyy-MM-dd HH:mm:ss"
        )

    def person_changed(self, text):
        if self.guard:
            return
        self.person = None if text == "全部样本" else text
        self.edge_ids = None
        self.refresh()

    def set_person(self, name):
        found = self.people.findItems(name, Qt.MatchExactly)
        if found:
            self.people.setCurrentItem(found[0])

    def set_mode(self, mode):
        if mode == "charts":
            from chart_ui import ChartWindow

            if not hasattr(self, "chart_window"):
                self.chart_window = ChartWindow()
            self.chart_window.showMaximized()
            self.chart_window.raise_()
            self.chart_window.activateWindow()
            self.nav["charts"].setChecked(False)
        elif mode == "review":
            from cleaning_ui import CleaningWindow

            if not hasattr(self, "cleaning_window"):
                self.cleaning_window = CleaningWindow(self.model.data)
            self.cleaning_window.showMaximized()
            self.cleaning_window.raise_()
            self.cleaning_window.activateWindow()
            self.nav["review"].setChecked(False)
        elif mode == "funds":
            self.scenario(3)
        else:
            self.scenario(1)

    def scenario(self, n):
        self.guard = True
        self.mode = {1: "joint", 2: "review", 3: "funds"}[n]
        self.person = None if n == 3 else "沈海辰"
        self.people.setCurrentRow(0 if n == 3 else 1)
        self.calls.setChecked(n != 3)
        self.funds.setChecked(n != 2)
        self.start.setDateTime(
            QDateTime.fromString(
                "2016-02-20 " + ("20:00:00" if n == 3 else "19:00:00"), "yyyy-MM-dd HH:mm:ss"
            )
        )
        self.end.setDateTime(
            QDateTime.fromString(
                "2016-02-21 00:00:00" if n == 3 else "2016-02-20 21:00:00", "yyyy-MM-dd HH:mm:ss"
            )
        )
        self.edge_ids = None
        self.selected = {1: "f1", 2: "c1", 3: "f3"}[n]
        self.guard = False
        self.refresh()

    def apply_time(self):
        a, b = self.time_range()
        if a >= b:
            QMessageBox.information(self, "时间范围", "结束时间需要晚于开始时间。")
            return
        self.edge_ids = None
        self.refresh()

    def whole_day(self):
        self.brush("2016-02-20 00:00:00", "2016-02-21 00:00:00")

    def brush(self, a, b):
        self.start.setDateTime(QDateTime.fromString(a, "yyyy-MM-dd HH:mm:ss"))
        self.end.setDateTime(QDateTime.fromString(b, "yyyy-MM-dd HH:mm:ss"))
        self.edge_ids = None
        self.refresh()

    def refresh(self, *_):
        if self.guard:
            return
        a, b = self.time_range()
        kinds = [k for k, cb in [("calls", self.calls), ("funds", self.funds)] if cb.isChecked()]
        self.visible = self.model.query(self.person, kinds, a, b)
        if self.selected not in [g["id"] for g in self.visible]:
            self.selected = self.visible[0]["id"] if self.visible else None
        self.heading.setText(
            {"joint": "人员联合分析", "review": "清洗核对预览", "funds": "资金路径演示"}[self.mode]
            + " / "
            + (self.person or "全部样本")
        )
        for mode, bn in self.nav.items():
            bn.setChecked(mode == self.mode)
        self.summary.setText(
            f"当前片段：{len(self.visible)} 组匹配预览 / {sum(len(g['sources']) for g in self.visible)} 条来源  ·  {sum(bool(g['issues']) for g in self.visible)} 组存在字段疑点  ·  不作为去重后的正式统计"
        )
        self.table_groups = [g for g in self.visible if not self.edge_ids or g["id"] in self.edge_ids]
        self.guard = True
        self.table.setRowCount(len(self.table_groups))
        for i, g in enumerate(self.table_groups):
            vals = [
                g["time"][11:] + (" / " + g["end_time"][11:] if g["time"] != g["end_time"] else ""),
                "通信" if g["kind"] == "calls" else "资金",
                g["from"] + " → " + g["to"],
                quantity(g),
                str(len(g["sources"])) + " 条",
                g["status"],
            ]
            for j, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setToolTip(val)
                self.table.setItem(i, j, item)
                if g["issues"]:
                    item.setForeground(QColor(AMBER))
            if g["id"] == self.selected:
                self.table.selectRow(i)
        self.guard = False
        self.graph.draw(self.visible, self.person, self.selected)
        self.timeline.set_data(self.visible, a, b, self.selected)
        self.render_details()

    def choose_edge(self, ids):
        self.edge_ids = ids
        self.selected = ids[0]
        self.refresh()

    def clear_edge(self):
        self.edge_ids = None
        self.refresh()

    def row_selected(self):
        if not self.guard and self.table.currentRow() >= 0:
            self.select_group(self.table_groups[self.table.currentRow()]["id"])

    def select_group(self, gid):
        if gid not in [g["id"] for g in self.visible]:
            return
        self.selected = gid
        if self.edge_ids and gid not in self.edge_ids:
            self.edge_ids = None
        self.refresh()

    def render_details(self):
        g = self.model.get(self.selected)
        if not g:
            self.details.setPlainText("当前范围没有记录。可选择其他人物、图层或扩大时间范围。")
            return
        esc = html.escape
        parts = [
            f'<h2 style="color:{INK}">{esc(g["from"])} → {esc(g["to"])}</h2>',
            f'<h2 style="color:{BLUE if g["kind"]=="calls" else GREEN}">{esc(quantity(g))}</h2>',
            f'<p>{esc(g["time"])}</p>',
            f'<p style="color:{AMBER}">{esc(g["status"])}<br>本页为匹配预览，尚未确认独立事件。</p>',
            f'<p><b>{len(g["sources"])} 条原始来源</b></p>',
        ]
        for i, r in enumerate(g["sources"], 1):
            parts.append(
                f'<hr><h3>来源 {i} · {esc(r["file"])}</h3><p>{esc(r["sheet"])} · 第 {r["row"]} 行</p><p>时间：{esc(r["time"])}<br>方向：{esc(r["direction"])}</p>'
            )
            parts.append(f'<p>主叫/付款：<br>{esc(r["from_id"])}<br>被叫/收款：<br>{esc(r["to_id"])}</p>')
            parts.append(
                f'<p>时长：<b>{r["duration"]} 秒</b></p>'
                if g["kind"] == "calls"
                else f'<p>金额：<b>{money(r["amount"])}</b><br>币种：<b>{esc(r["currency"] or "未提供")}</b></p>'
            )
        if self.mode == "review":
            parts.append(
                "<hr><b>建议处理</b><p>保持两侧原值。确认同一通话时保留冲突，不自动取平均或覆盖。演示版不执行合并。</p>"
            )
        self.details.setHtml(
            '<div style="font-family:Microsoft YaHei UI;font-size:13px;line-height:1.55">'
            + "".join(parts)
            + "</div>"
        )

    def show_raw(self):
        g = self.model.get(self.selected)
        if not g:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("原始记录对照 · " + g["id"])
        dlg.resize(1050, 670)
        vl = QVBoxLayout(dlg)
        vl.addWidget(label(g["from"] + " → " + g["to"] + " · " + g["status"], "heading"))
        tabs = QTabWidget()
        vl.addWidget(tabs, 1)
        for r in g["sources"]:
            page = QWidget()
            pv = QVBoxLayout(page)
            info = label(f"{r['path']}\n{r['sheet']} · 第 {r['row']} 行 · 原始文件只读", "muted")
            info.setWordWrap(True)
            pv.addWidget(info)
            table = QTableWidget(len(r["raw"]), 4)
            table.setHorizontalHeaderLabels(["字段", "原始值", "单元格", "Excel 类型"])
            table.verticalHeader().hide()
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.setAlternatingRowColors(True)
            for i, (k, v) in enumerate(r["raw"].items()):
                for j, s in enumerate(
                    [k, "（空）" if v["value"] is None else str(v["value"]), v["cell"], v["type"]]
                ):
                    table.setItem(i, j, QTableWidgetItem(s))
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
            pv.addWidget(table)
            tabs.addTab(page, r["file"])
        vl.addWidget(button("关闭", dlg.accept))
        dlg.exec()

    def identity_info(self):
        QMessageBox.information(
            self,
            "人员归属说明",
            "本演示按原始话单的机主姓名、账单的户主姓名组织画面。\n\n同名不等于身份已经核实；正式方案需要归属核对及依据。\n本演示没有写入或确认任何人员归属。",
        )

    def capture(self):
        folder = HERE / "运行截图"
        folder.mkdir(exist_ok=True)
        p = folder / f'{self.mode}-{self.selected or "empty"}.png'
        self.grab().save(str(p))
        self.statusBar().showMessage("已保存当前实际运行截图：" + str(p), 8000)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(STYLE)
    for p in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"]:
        QFontDatabase.addApplicationFont(p)
    if "--charts" in sys.argv:
        from chart_ui import ChartWindow

        window = ChartWindow()
    elif "--cleaning" in sys.argv:
        from cleaning_ui import CleaningWindow

        window = CleaningWindow(load_data("demo_data.json"))
    else:
        window = Main()
    window.showMaximized()
    if "--self-test" in sys.argv:
        app.processEvents()
        assert len(window.visible) == 6 and window.selected == "f1"
        window.scenario(2)
        assert (
            len(window.visible) == 4
            and "103" in window.details.toPlainText()
            and "98" in window.details.toPlainText()
        )
        window.scenario(3)
        assert len(window.visible) == 5 and window.selected == "f3"
        window.brush("2016-02-20 23:20:00", "2016-02-20 23:21:00")
        assert [g["id"] for g in window.visible] == ["f3"]
        window.scenario(1)
        assert window.table.rowCount() == 6
        print("PASS: initial selection, conflict details, funds path, time filtering, reset")
        window.close()
        return 0
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        (HERE / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
