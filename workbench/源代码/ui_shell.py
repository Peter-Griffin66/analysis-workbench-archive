"""Optimized interface (preview): the original workbench layout with the full-data engine underneath.

Design rules
- One clear starting point (首页) with tasks and automatically found leads.
- Five tabs in the original blue header instead of ten side-menu pages.
- Person first: the joint analysis page always centres on one person; unnamed numbers are grouped.
- Plain words; routine statuses are not shown, only things that need attention.
- One evidence panel with visible buttons on every page (no hidden right-click-only actions).
"""

import html
import math
from datetime import datetime, timedelta
from decimal import Decimal

from PySide6.QtCore import QDate, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

import analysis as A
import importer
import leads as L
import theme
from graph_view import NetworkView
from widgets import DataTable, EvidenceDialog
from workspace import Workspace

BLUE = "#128dde"
HEADER = "#05a8e8"
SIDEBAR = "#213449"
INK = "#263b50"
MUTED = "#71869a"
AMBER = "#b67719"

STYLE = theme.STYLE + f"""
QWidget{{font-size:14px;color:{INK};}}
QMainWindow,QWidget#plane{{background:#f2f5f9;}}
QWidget#header{{background:{HEADER};}}
QWidget#header QLabel#brand{{color:white;font-size:20px;font-weight:600;background:transparent;}}
QWidget#header QPushButton#tab{{background:transparent;border:0;border-radius:0;color:white;padding:0 20px;font-size:15px;
  min-height:58px;border-bottom:3px solid transparent;}}
QWidget#header QPushButton#tab:hover{{background:#0a9ad8;}}
QWidget#header QPushButton#tab:checked{{background:#008dce;border-bottom:3px solid white;font-weight:600;}}
QWidget#header QPushButton#headeraction,QWidget#header QToolButton{{background:transparent;color:white;border:1px solid rgba(255,255,255,0.7);
  border-radius:4px;padding:6px 14px;font-size:13px;}}
QWidget#header QPushButton#headeraction:hover,QWidget#header QToolButton:hover{{background:#0a9ad8;}}
QWidget#sidebar{{background:{SIDEBAR};}}
QWidget#sidebar QLabel{{color:#9fb6c9;background:transparent;font-size:12px;}}
QWidget#sidebar QLineEdit{{background:#2d485f;border:1px solid #405b70;color:white;padding:6px 8px;}}
QWidget#sidebar QListWidget{{background:{SIDEBAR};border:0;color:#d7e6f2;outline:0;}}
QWidget#sidebar QListWidget::item{{padding:9px 12px;}}
QWidget#sidebar QListWidget::item:selected{{background:#285675;color:white;border-left:3px solid {HEADER};}}
QWidget#sidebar QPushButton#lead{{background:#2d485f;color:#e5f1fa;border:1px solid #405b70;text-align:left;padding:9px 10px;font-size:13px;}}
QWidget#sidebar QPushButton#lead:hover{{background:#35576f;}}
QPushButton{{background:white;border:1px solid #d8e3ed;border-radius:4px;padding:7px 14px;}}
QPushButton:hover{{background:#eaf5fd;border-color:#83c4eb;}}
QPushButton#primary{{background:{BLUE};color:white;border-color:{BLUE};font-weight:600;}}
QPushButton#primary:hover{{background:#0f7cc4;}}
QPushButton#link{{border:0;background:transparent;color:{BLUE};padding:2px 4px;}}
QPushButton#link:hover{{text-decoration:underline;}}
QPushButton#pill{{border-radius:15px;padding:5px 16px;color:{MUTED};}}
QPushButton#pill:checked{{color:white;font-weight:600;}}
QPushButton#seg{{border-radius:0;padding:8px 10px;}}
QPushButton#seg:checked{{background:#e3f1fc;border-color:{BLUE};color:{BLUE};font-weight:600;}}
QPushButton#charttab{{border:0;border-bottom:2px solid transparent;border-radius:0;padding:8px 14px;background:transparent;color:{MUTED};}}
QPushButton#charttab:checked{{color:{BLUE};border-bottom:2px solid {BLUE};font-weight:600;}}
QPushButton#chip{{border-radius:13px;padding:3px 12px;background:#fff4df;border-color:#f0d39e;color:#7a5300;font-size:13px;}}
QFrame#card{{background:white;border:1px solid #dce5ed;border-radius:8px;}}
QFrame#tile{{background:white;border:1px solid #dce5ed;border-radius:10px;}}
QFrame#tile:hover{{border-color:#83c4eb;background:#f7fbff;}}
QFrame#leadrow{{background:white;border:0;border-bottom:1px solid #edf1f5;}}
QLabel#h1{{font-size:20px;font-weight:600;background:transparent;}}
QLabel#h2{{font-size:16px;font-weight:600;background:transparent;}}
QLabel#muted{{color:{MUTED};font-size:13px;background:transparent;}}
QLabel#tag{{border-radius:3px;padding:2px 8px;font-size:12px;font-weight:600;}}
QLabel#notice{{color:#7a5300;background:#fff4df;padding:7px 12px;border-radius:4px;font-size:13px;}}
QHeaderView::section{{font-size:13px;padding:7px;}}
QTableView{{font-size:14px;}}
"""

TAG_COLORS = {
    "cash": ("#fde8e8", "#b3261e"),
    "fast": ("#fff1db", "#9a5b00"),
    "device": ("#ece8fd", "#5638c7"),
    "diff": ("#e6f3fc", "#1757ac"),
    "call": ("#e3f6ef", "#0f6e50"),
}


def lab(text="", name="", wrap=False, rich=False):
    w = QLabel(text)
    w.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def btn(text, callback=None, name="", tip=""):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if callback:
        b.clicked.connect(callback)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def card(layout_cls=QVBoxLayout, margins=(16, 14, 16, 14), spacing=10):
    f = QFrame()
    f.setObjectName("card")
    lay = layout_cls(f)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return f, lay


def clear_layout(layout):
    """Remove widgets now (deleteLater alone leaves them visible until the event loop runs)."""
    while layout.count():
        w = layout.takeAt(0).widget()
        if w:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def soft(color, alpha=0.12):
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def name(ws, key):
    return ws.label(key).replace("未记载姓名", "未登记号码")


def tag(text, kind):
    bg, fg = TAG_COLORS.get(kind, ("#eef2f6", INK))
    t = lab(text, "tag")
    t.setStyleSheet(f"background:{bg};color:{fg};")
    t.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return t


# ====================================================================== shared pieces


class EvidencePanel(QFrame):
    """Right-hand panel in the style of the original 所选记录组 / 原始证据 panel, with visible buttons."""

    def __init__(self, shell):
        super().__init__()
        self.shell, self.ws = shell, shell.ws
        self.setObjectName("card")
        self.setMinimumWidth(320)
        self.setMaximumWidth(380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        self.heading = lab("所选内容", "muted")
        lay.addWidget(self.heading)
        from PySide6.QtWidgets import QTextBrowser

        self.body = QTextBrowser()
        self.body.setStyleSheet("QTextBrowser{border:0;background:transparent;}")
        self.body.setOpenLinks(False)
        lay.addWidget(self.body, 1)
        self.buttons = QVBoxLayout()
        self.buttons.setSpacing(8)
        lay.addLayout(self.buttons)

    def _html(self, parts):
        self.body.setHtml(
            f"<div style='font-family:Microsoft YaHei UI;font-size:14px;line-height:1.55;color:{INK}'>{''.join(parts)}</div>"
        )

    def _buttons(self, items):
        clear_layout(self.buttons)
        for i, (text, cb) in enumerate(items):
            self.buttons.addWidget(btn(text, cb, "primary" if i == 0 else ""))

    def show_event(self, e):
        ws, esc = self.ws, html.escape
        color = theme.FUNDS if e["kind"] == "funds" else theme.CALLS
        hints = L.event_hints(ws, e)
        parts = [
            f"<div style='font-size:19px;font-weight:600'>{esc(name(ws, e['src']))} → {esc(name(ws, e['dst']))}</div>",
            f"<div style='font-size:24px;font-weight:600;color:{color};margin-top:6px'>{esc(L.kind_word(e))} · {esc(L.value_text(e))}</div>",
            f"<div style='color:{MUTED};margin-top:2px'>{esc(e['time'])}"
            + (f" 至 {esc(e['end_time'][11:])}" if e["end_time"] != e["time"] else "")
            + "</div>",
            f"<p style='margin-top:10px'>{esc(L.status_plain(e))}</p>",
        ]
        for h in hints:
            parts.append(f"<p style='color:{AMBER};margin:2px 0'>⚠ {esc(h)}</p>")
        recs = ws.records_of(e)
        parts.append(f"<hr><b>来源记录 {len(recs)} 份</b>")
        for r in recs:
            parts.append(
                f"<p style='margin:6px 0'>{esc(r['file'])}<br><span style='color:{MUTED}'>{esc(r['sheet'])} · 第 {r['row']} 行 · "
                f"{esc(r.get('raw_direction') or '')} · {esc(r['time'] or '缺少时间')}</span></p>"
            )
        self.heading.setText("所选往来 / 原始证据")
        self._html(parts)
        items = [
            (
                "展开全部原始字段",
                lambda: EvidenceDialog(
                    ws, recs, f"{ws.label(e['src'])} → {ws.label(e['dst'])}", self, e["notes"]
                ).exec(),
            )
        ]
        if e["kind"] == "funds":
            items.append(("追踪这笔钱的去向", lambda: self.shell.open_trace(e["dst"], "down")))
        for key in (e["src"], e["dst"]):
            if key.startswith("p:") and key[2:] != self.shell.person:
                items.append((f"切换到 {key[2:]}", lambda k=key: self.shell.open_person(k[2:])))
        self._buttons(items)

    def show_person(self, name):
        p = A.person_profile(self.ws, name)
        esc = html.escape
        parts = [
            f"<div style='font-size:22px;font-weight:600'>{esc(name)}</div>",
            f"<div style='color:{MUTED}'>按文件名归组的人物，身份未核实</div><br>",
        ]
        if p["phones"]:
            parts.append(f"<b>手机号</b><br>{esc('、'.join(p['phones']))}<br>")
        if p["cards"]:
            parts.append(f"<b>银行卡</b><br>{esc('、'.join(p['cards']))}<br>")
        parts.append(f"<br><b>通话</b> {p['calls']:,} 次　<b>交易</b> {p['funds']:,} 笔<br>")
        if p["funds"]:
            parts.append(
                f"<b>收入</b> {esc(L.wan(p['total_in']))}　<b>支出</b> {esc(L.wan(p['total_out']))}<br>"
            )
        parts.append(f"<span style='color:{MUTED}'>{esc(p['first'][:10])} 至 {esc(p['last'][:10])}</span>")
        if p["alias_note"]:
            parts.append(f"<p style='color:{AMBER}'>⚠ {esc(p['alias_note'])}</p>")
        if len(p["devices"]) > 1:
            parts.append(f"<p>使用过 {len(p['devices'])} 部手机</p>")
        self.heading.setText("分析对象")
        self._html(parts)
        items = []
        if p["funds"]:
            items.append(("追踪他的资金去向", lambda: self.shell.open_trace("p:" + name, "down")))
        items.append(("查看统计图表", lambda: self.shell.go("charts")))
        self._buttons(items)

    def show_node(self, key, events):
        ws, esc = self.ws, html.escape
        if key.startswith("p:"):
            self.show_person(key[2:])
            return
        calls = sum(e["kind"] == "calls" for e in events)
        funds = [e for e in events if e["kind"] == "funds"]
        amount = sum((Decimal(e["amount"] or 0) for e in funds), Decimal(0))
        what = (
            "现金、费用等没有对方账户的交易"
            if key.startswith("c:")
            else "未在本案导入文件中的对象" if key.startswith("x:") else "合并显示的多个对象"
        )
        parts = [
            f"<div style='font-size:19px;font-weight:600'>{esc(ws.entities.full_label(key) if not key.startswith('o:') else ws.label(key))}</div>",
            f"<div style='color:{MUTED}'>{what}</div><br>",
            f"通话 {calls} 次　交易 {len(funds)} 笔" + (f"，共 {esc(L.wan(amount))}" if funds else ""),
        ]
        self.heading.setText("所选对象")
        self._html(parts)
        items = [
            (
                "在明细中只看它",
                lambda: self.shell.pages["joint"].filter_ids([e["id"] for e in events], ws.label(key)),
            )
        ]
        if funds and not key.startswith("o:"):
            items.append(("从这里追踪资金", lambda: self.shell.open_trace(key, "down")))
        self._buttons(items)

    def show_text(self, heading, parts, items=()):
        self.heading.setText(heading)
        self._html(parts)
        self._buttons(list(items))


class ActivityBars(QWidget):
    """Activity over time as stacked bars (calls + transfers) with lead markers; click or drag to pick a period."""

    rangePicked = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(118)
        self.setMouseTracking(True)
        self.buckets, self.marks, self.selected, self.drag = [], [], None, None

    def set_data(self, events, start, end, marks=(), selected=None):
        lo = datetime.fromisoformat(start[:10])
        hi = datetime.fromisoformat(end[:10]) + timedelta(days=1)
        days = max(1, (hi - lo).days)
        unit = "hour" if days <= 2 else "day" if days <= 120 else "week" if days <= 900 else "month"
        self.unit = unit

        def key(t):
            if unit == "hour":
                return (
                    datetime.fromisoformat(t[:13] + ":00:00")
                    if len(t) > 10
                    else datetime.fromisoformat(t[:10])
                )
            d = datetime.fromisoformat(t[:10])
            if unit == "week":
                d -= timedelta(days=d.weekday())
            if unit == "month":
                d = d.replace(day=1)
            return d

        b, d = {}, key(lo.isoformat(" "))
        while d < hi:
            b[d] = [0, 0]
            d = (
                d + (timedelta(hours=1) if unit == "hour" else timedelta(days=1 if unit == "day" else 7))
                if unit != "month"
                else (d.replace(year=d.year + 1, month=1) if d.month == 12 else d.replace(month=d.month + 1))
            )
        for e in events:
            k = key(e["time"])
            if k in b:
                b[k][0 if e["kind"] == "calls" else 1] += 1
        self.buckets = sorted(b.items())
        self.lo, self.hi = lo, hi
        self.marks = [m for m in marks if m[0] and lo <= datetime.fromisoformat(m[0][:10]) < hi]
        self.selected = selected
        self.update()

    def _x(self, d, w):
        return 60 + (d - self.lo).total_seconds() / max(1, (self.hi - self.lo).total_seconds()) * (w - 80)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("white"))
        if not self.buckets:
            return
        top, bottom = 22, h - 24
        mx = max(sum(v) for _, v in self.buckets) or 1
        n = len(self.buckets)
        bw = max(1.5, (w - 80) / n - 1.5)
        p.setFont(QFont(theme.FONT, 9))
        p.setPen(QPen(QColor("#e6edf4"), 1))
        p.drawLine(QPointF(60, bottom), QPointF(w - 20, bottom))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(0, top - 6, 54, 16), Qt.AlignRight, f"{mx}")
        p.drawText(QRectF(0, bottom - 10, 54, 16), Qt.AlignRight, "0")
        step = max(1, n // 8)
        fmt = {"hour": "%H:00", "day": "%m-%d"}.get(self.unit, "%Y-%m")
        for i, (d, _) in enumerate(self.buckets):
            if i % step == 0:
                p.drawText(QRectF(self._x(d, w) - 30, bottom + 4, 60, 16), Qt.AlignCenter, d.strftime(fmt))
        if self.selected and self.unit != "hour":
            a, b = (datetime.fromisoformat(x[:10]) for x in self.selected)
            x1, x2 = self._x(a, w), self._x(b + timedelta(days=1), w)
            p.fillRect(QRectF(x1, top - 4, max(3, x2 - x1), bottom - top + 4), QColor(18, 141, 222, 38))
        self.hits = []
        for d, (calls, funds) in self.buckets:
            x = self._x(d, w)
            hc = (bottom - top) * calls / mx
            hf = (bottom - top) * funds / mx
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.CALLS))
            p.drawRect(QRectF(x, bottom - hc, bw, hc))
            p.setBrush(QColor(theme.FUNDS))
            p.drawRect(QRectF(x, bottom - hc - hf, bw, hf))
            self.hits.append((QRectF(x - 1, top, bw + 2, bottom - top), d, calls, funds))
        for t, text in self.marks:
            x = self._x(datetime.fromisoformat(t), w) + (bw / 2 if self.unit != "hour" else 0)
            p.setBrush(QColor("#e07a00"))
            p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(x, top + 2), QPointF(x - 6, top - 8), QPointF(x + 6, top - 8)]))
        if self.drag and abs(self.drag[1] - self.drag[0]) > 4:
            a, b = sorted(self.drag)
            p.fillRect(QRectF(a, top - 4, b - a, bottom - top + 4), QColor(18, 141, 222, 50))

    def _bucket_end(self, d):
        if self.unit in ("day", "hour"):
            return d
        if self.unit == "week":
            return d + timedelta(days=6)
        nxt = d.replace(year=d.year + 1, month=1) if d.month == 12 else d.replace(month=d.month + 1)
        return nxt - timedelta(days=1)

    def _date_at(self, x):
        t = self.lo + (self.hi - self.lo) * max(0, min(1, (x - 60) / max(1, self.width() - 80)))
        return t.strftime("%Y-%m-%d")

    def mouseMoveEvent(self, e):
        if self.drag:
            self.drag[1] = e.position().x()
            self.update()
            return
        for rect, d, c, f in getattr(self, "hits", []):
            if rect.contains(e.position()):
                label = d.strftime("%Y-%m-%d %H:00" if self.unit == "hour" else "%Y-%m-%d") + (
                    {"hour": "", "day": "", "week": " 所在周", "month": " 当月"}[self.unit]
                )
                QToolTip.showText(
                    e.globalPosition().toPoint(),
                    theme.tip(f"{label}\n通话 {c} 次 · 交易 {f} 笔\n单击查看这段时间"),
                    self,
                )
                return
        for t, text in self.marks:
            if (
                abs(self._x(datetime.fromisoformat(t), self.width()) - e.position().x()) < 7
                and e.position().y() < 30
            ):
                QToolTip.showText(e.globalPosition().toPoint(), theme.tip("重点线索\n" + text), self)
                return
        QToolTip.hideText()

    def mousePressEvent(self, e):
        self.drag = [e.position().x(), e.position().x()]

    def mouseReleaseEvent(self, e):
        drag, self.drag = self.drag, None
        if not drag:
            return
        if abs(drag[1] - drag[0]) > 8:
            a, b = sorted(drag)
            self.rangePicked.emit(self._date_at(a), self._date_at(b))
            return
        for rect, d, c, f in getattr(self, "hits", []):
            if rect.contains(e.position()) and (c or f):
                self.rangePicked.emit(d.strftime("%Y-%m-%d"), self._bucket_end(d).strftime("%Y-%m-%d"))
                return


class Tile(QFrame):
    def __init__(self, icon, color, title, desc, hint, callback):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.callback = callback
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(6)
        i = lab(icon)
        i.setAlignment(Qt.AlignCenter)
        i.setFixedSize(44, 44)
        i.setStyleSheet(
            f"background:{soft(color)};color:{color};border-radius:22px;font-size:22px;font-weight:600;"
        )
        lay.addWidget(i)
        lay.addSpacing(6)
        lay.addWidget(lab(title, "h2"))
        lay.addWidget(lab(desc, "muted", True))
        lay.addStretch()
        h = lab(hint)
        h.setStyleSheet(f"color:{color};font-weight:600;background:transparent;")
        lay.addWidget(h)
        self.setMinimumHeight(190)

    def mousePressEvent(self, e):
        self.callback()


# ====================================================================== pages


class StartPage(QWidget):
    key = "start"

    def __init__(self, shell):
        super().__init__()
        self.shell, self.ws = shell, shell.ws
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 26, 40, 24)
        outer.setSpacing(18)
        s = self.ws.summary()
        outer.addWidget(lab("开始分析", "h1"))
        outer.addWidget(
            lab(
                f"当前案件：{s['files']} 份源表 · {s['records']:,} 条记录 · {s['people']} 人 · {s['span'][0]} 至 {s['span'][1]}　　原始文件只读",
                "muted",
            )
        )
        tiles = QGridLayout()
        tiles.setSpacing(16)
        people = self.ws.people
        tiles.addWidget(
            Tile(
                "人",
                BLUE,
                "分析一个人",
                "查看一个人的通话和资金往来，以及和谁联系最多。",
                f"{len(people)} 人可选  →",
                lambda: shell.open_person(shell.person),
            ),
            0,
            0,
        )
        tiles.addWidget(
            Tile(
                "¥",
                theme.FUNDS,
                "追踪一笔钱",
                "从一个账户或一笔存款出发，看钱去了哪里、从哪里来。",
                "按时间先后逐步追踪  →",
                lambda: shell.go("trace"),
            ),
            0,
            1,
        )
        tiles.addWidget(
            Tile(
                "!",
                "#e07a00",
                "核对数据问题",
                "缺少对方账户、卡号被截断、日期写错等需要人工确认的记录。",
                f"{shell.to_check} 条待确认  →",
                lambda: shell.go("cleaning"),
            ),
            0,
            2,
        )
        tiles.addWidget(
            Tile(
                "+",
                "#5638c7",
                "导入新数据",
                "添加话单或银行流水 Excel，自动识别列并保存为模板。",
                "支持 .xlsx  →",
                shell.import_files,
            ),
            0,
            3,
        )
        outer.addLayout(tiles)
        lead_card, ll = card(margins=(22, 16, 22, 10), spacing=0)
        head = QHBoxLayout()
        head.addWidget(lab("重点线索", "h2"))
        head.addSpacing(10)
        head.addWidget(lab("系统根据全部数据自动发现，按金额和类型排序；只是线索，需要人工核实。", "muted"))
        head.addStretch()
        ll.addLayout(head)
        ll.addSpacing(8)
        for lead in L.top_leads(shell.leads, 5):
            ll.addWidget(self.lead_row(lead))
        outer.addWidget(lead_card)
        outer.addStretch()
        foot = QHBoxLayout()
        foot.addWidget(
            lab(
                f"已自动合并 {s['matched']} 组双方都有的通话/交易记录 · 人物按文件名归组，身份未核实", "muted"
            )
        )
        foot.addStretch()
        outer.addLayout(foot)

    def lead_row(self, lead):
        row = QFrame()
        row.setObjectName("leadrow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 12, 0, 12)
        lay.setSpacing(14)
        t = tag(lead["tag"], lead["kind"])
        t.setFixedWidth(110)
        t.setAlignment(Qt.AlignCenter)
        lay.addWidget(t, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        title = lab(lead["title"])
        title.setStyleSheet("font-size:15px;font-weight:600;background:transparent;")
        text.addWidget(title)
        text.addWidget(lab(lead["detail"], "muted", True))
        lay.addLayout(text, 1)
        lay.addWidget(btn("查看  →", lambda l=lead: self.shell.open_lead(l)), 0, Qt.AlignVCenter)
        return row


class JointPage(QWidget):
    key = "joint"

    def __init__(self, shell):
        super().__init__()
        self.shell, self.ws = shell, shell.ws
        self.window = None
        self.filter = None
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        # left: people + leads (original sidebar)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 16, 12, 14)
        sl.setSpacing(8)
        sl.addWidget(lab("分析对象"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索人名、号码或卡号")
        self.search.textChanged.connect(self.filter_people)
        sl.addWidget(self.search)
        self.people = QListWidget()
        counts = {p: len(self.ws.query_events(p)) for p in self.ws.people}
        for p in sorted(self.ws.people, key=lambda p: -counts[p]):
            it = QListWidgetItem(f"{p}")
            it.setData(Qt.UserRole, p)
            it.setToolTip(f"{counts[p]} 次往来")
            self.people.addItem(it)
        self.people.currentItemChanged.connect(
            lambda cur, prev: cur and self.shell.set_person(cur.data(Qt.UserRole))
        )
        sl.addWidget(self.people, 1)
        sl.addWidget(lab("此人的重点线索"))
        self.lead_box = QVBoxLayout()
        self.lead_box.setSpacing(6)
        sl.addLayout(self.lead_box)
        root.addWidget(side)
        # centre
        centre = QWidget()
        cl = QVBoxLayout(centre)
        cl.setContentsMargins(18, 14, 12, 12)
        cl.setSpacing(10)
        top = QHBoxLayout()
        self.heading = lab("联合分析", "h1")
        top.addWidget(self.heading)
        top.addStretch()
        self.pill_calls = self.pill("通话", theme.CALLS)
        self.pill_funds = self.pill("资金", theme.FUNDS)
        top.addWidget(self.pill_calls)
        top.addWidget(self.pill_funds)
        top.addSpacing(10)
        self.top_n = QComboBox()
        for n in (5, 8, 15):
            self.top_n.addItem(f"显示前 {n} 个对象", n)
        self.top_n.setCurrentIndex(1)
        self.top_n.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.top_n)
        cl.addLayout(top)
        scope = QHBoxLayout()
        self.preset = QComboBox()
        self.preset.addItems(["全部时间", "数据最后 30 天", "数据最后 90 天"])
        self.preset.currentIndexChanged.connect(self.preset_changed)
        scope.addWidget(self.preset)
        self.chip = btn("", self.clear_window, "chip")
        self.chip.hide()
        scope.addWidget(self.chip)
        scope.addSpacing(8)
        self.summary = lab("", "muted")
        scope.addWidget(self.summary)
        scope.addStretch()
        cl.addLayout(scope)
        graph_card, gl = card(margins=(12, 8, 12, 8), spacing=4)
        legend = lab(
            f"<span style='color:{theme.CALLS}'>━</span> 通话　<span style='color:{theme.FUNDS}'>━</span> 转账　"
            f"<span style='color:#8a96a3'>▭</span> 现金/费用　<span style='color:#8a96a3'>◌</span> 合并的号码　"
            f"<span style='color:{AMBER}'>⚠</span> 需要核对　　线越粗，次数或金额越大 · 单击查看 · 双击人物切换",
            "muted",
            rich=True,
        )
        gl.addWidget(legend)
        self.graph = NetworkView(self.ws)
        self.graph.setStyleSheet("QGraphicsView{border:0;}")
        self.graph.nodeClicked.connect(self.node_clicked)
        self.graph.nodeActivated.connect(lambda k: k.startswith("p:") and self.shell.set_person(k[2:]))
        self.graph.edgeClicked.connect(self.edge_clicked)
        gl.addWidget(self.graph, 1)
        bars_card, bl = card(margins=(14, 10, 14, 6), spacing=2)
        bh = QHBoxLayout()
        bh.addWidget(lab("往来时间分布", "h2"))
        bh.addSpacing(8)
        bh.addWidget(lab("紫色 通话 · 绿色 交易 · ▼ 重点线索 · 单击柱子或拖动选择时间段", "muted"))
        bh.addStretch()
        bl.addLayout(bh)
        self.bars = ActivityBars()
        self.bars.rangePicked.connect(self.set_window)
        bl.addWidget(self.bars)
        self.table = DataTable(title="往来明细")
        self.table.selected.connect(self.row_selected)
        self.table.activated.connect(
            lambda e: EvidenceDialog(
                self.ws,
                self.ws.records_of(e),
                f"{self.ws.label(e['src'])} → {self.ws.label(e['dst'])}",
                self,
                e["notes"],
            ).exec()
        )
        self.table.set_warn(lambda e: bool(L.event_hints(self.ws, e)))
        lower = QWidget()
        lw = QVBoxLayout(lower)
        lw.setContentsMargins(0, 0, 0, 0)
        lw.setSpacing(10)
        lw.addWidget(bars_card)
        lw.addWidget(self.table, 1)
        split = QSplitter(Qt.Vertical)
        split.setHandleWidth(8)
        split.addWidget(graph_card)
        split.addWidget(lower)
        split.setSizes([430, 400])
        cl.addWidget(split, 1)
        root.addWidget(centre, 1)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 14, 16, 12)
        self.evidence_slot = rl
        root.addWidget(right)

    def pill(self, text, color):
        b = btn(text, self.refresh, "pill")
        b.setCheckable(True)
        b.setChecked(True)
        b.setStyleSheet(f"QPushButton#pill:checked{{background:{color};border-color:{color};}}")
        return b

    def filter_people(self, text):
        t = text.strip()
        for i in range(self.people.count()):
            it = self.people.item(i)
            p = it.data(Qt.UserRole)
            person = self.ws.entities.persons[p]
            hit = (
                not t
                or t in p
                or any(t in x for x in person.identifiers())
                or any(t in a for a in person.aliases)
            )
            it.setHidden(not hit)

    def kinds(self):
        return tuple(
            k for k, b in (("calls", self.pill_calls), ("funds", self.pill_funds)) if b.isChecked()
        ) or ("calls", "funds")

    def preset_changed(self, i):
        self.window = None
        self.refresh()

    def span(self):
        a, b = self.ws.date_span()
        if self.window:
            return self.window
        i = self.preset.currentIndex()
        if i:
            days = 30 if i == 1 else 90
            a = (datetime.fromisoformat(b) - timedelta(days=days)).strftime("%Y-%m-%d")
        return a, b

    def set_window(self, a, b):
        self.window = (a, b)
        self.chip.setText(f"{a} 至 {b}  ✕" if a != b else f"{a}  ✕")
        self.chip.show()
        self.filter = None
        self.refresh()

    def clear_window(self):
        self.window = None
        self.chip.hide()
        self.refresh()

    def show_leads(self):
        clear_layout(self.lead_box)
        mine = L.leads_for(self.shell.leads, self.shell.person, 4)
        for i, lead in enumerate(mine, 1):
            text = f"{i}  {L.short_title(lead, self.shell.person)}"
            b = btn(
                text,
                lambda checked=False, l=lead: self.open_lead(l),
                "lead",
                lead["title"] + "\n" + lead["detail"],
            )
            b.setText(self.elide(text, b, 196))
            self.lead_box.addWidget(b)
        if not mine:
            self.lead_box.addWidget(lab("暂无自动发现的线索", ""))

    def elide(self, text, widget, width=200):
        return widget.fontMetrics().elidedText(text, Qt.ElideRight, width)

    def open_lead(self, lead):
        times = [self.ws.event_by_id[i]["time"] for i in lead["events"] if i in self.ws.event_by_id]
        if times:
            self.set_window(min(times)[:10], max(times)[:10])
            first = self.ws.event_by_id[lead["events"][0]]
            for i, row in enumerate(self.table.rows()):
                if row["id"] == first["id"]:
                    self.table.view.selectRow(i)
                    break
        else:
            self.shell.evidence.show_text(
                "重点线索",
                [
                    f"<div style='font-size:17px;font-weight:600'>{html.escape(lead['title'])}</div><p>{html.escape(lead['detail'])}</p>"
                ],
            )

    def refresh(self, *_):
        p = self.shell.person
        if not p:
            return
        self.people.blockSignals(True)
        for i in range(self.people.count()):
            if self.people.item(i).data(Qt.UserRole) == p:
                self.people.setCurrentRow(i)
        self.people.blockSignals(False)
        self.heading.setText(f"联合分析 / {p}")
        a, b = self.span()
        kinds = self.kinds()
        self.net = A.network(self.ws, p, kinds, a, b, top_n=self.top_n.currentData(), group_unnamed=True)
        self.graph.set_network(self.net, "radial")
        events = sorted(self.ws.query_events(p, kinds, a, b), key=lambda e: e["time"])
        self.events = events
        rows = [e for e in events if not self.filter or e["id"] in self.filter[0]]
        self.fill_table(rows)
        all_events = self.ws.query_events(p, kinds, *self.ws.date_span())
        marks = [
            (self.ws.event_by_id[l["events"][0]]["time"], l["title"])
            for l in L.leads_for(self.shell.leads, p, 10)
            if l["events"] and l["events"][0] in self.ws.event_by_id
        ]
        self.bars.set_data(
            all_events if not self.window else events,
            *(self.ws.date_span() if not self.window else (a, b)),
            marks=marks,
            selected=None,
        )
        attention = sum(bool(L.event_hints(self.ws, e)) for e in events)
        self.summary.setText(
            f"{a} 至 {b} · {len(events):,} 次往来" + (f" · {attention} 条需要核对" if attention else "")
        )
        self.shell.evidence.show_person(p)
        self.show_leads()

    def fill_table(self, rows):
        p = "p:" + self.shell.person
        other = lambda e: e["dst"] if e["src"] == p else e["src"]  # noqa: E731
        cols = [
            ("时间", lambda e: e["time"][:16]),
            ("类型", lambda e: L.kind_word(e)),
            ("对方", lambda e: name(self.ws, other(e))),
            ("方向", lambda e: "发出 →" if e["src"] == p else "← 收到"),
            (
                "金额 / 时长",
                lambda e: L.value_text(e),
                lambda e: float(e["amount"] or 0) if e["kind"] == "funds" else (e["duration"] or 0),
                True,
            ),
            (
                "需要注意",
                lambda e: "⚠ " + "；".join(L.event_hints(self.ws, e)) if L.event_hints(self.ws, e) else "",
            ),
        ]
        self.table.title.setText("往来明细" + (f" · 只看 {self.filter[1]}" if self.filter else ""))
        self.table.set_rows(rows, cols, widths=[140, 56, 200, 70, 150, 300])

    def row_selected(self, e):
        if e:
            self.shell.evidence.show_event(e)
            self.graph.highlight([e["src"], e["dst"]], [e["id"]])

    def clear_filter(self):
        self.filter = None
        self.fill_table(self.events)
        self.graph.highlight()

    def filter_ids(self, ids, name):
        self.filter = (set(ids), name)
        self.fill_table([e for e in self.events if e["id"] in self.filter[0]])
        self.graph.highlight(event_ids=ids)

    def node_clicked(self, key):
        self.graph.highlight([key])
        rel = [e for e in self.events if key in (e["src"], e["dst"])]
        if key.startswith("o:"):
            n = next(x for x in self.net["nodes"] if x["key"] == key)
            rel = [self.ws.event_by_id[i] for i in n["ids"]]
        self.shell.evidence.show_node(key, rel)

    def edge_clicked(self, edge):
        events = [self.ws.event_by_id[i] for i in edge["ids"]]
        name = f"{self.ws.label(edge['src'])} → {self.ws.label(edge['dst'])}"
        self.filter_ids(edge["ids"], name)
        if len(events) == 1:
            self.shell.evidence.show_event(events[0])
            return
        esc = html.escape
        total = sum((Decimal(e["amount"] or 0) for e in events), Decimal(0))
        parts = [
            f"<div style='font-size:19px;font-weight:600'>{esc(name)}</div>",
            f"<div style='font-size:22px;font-weight:600;color:{theme.FUNDS if edge['kind'] == 'funds' else theme.CALLS}'>"
            + (
                f"转账 {len(events)} 笔 · {esc(L.wan(total))}"
                if edge["kind"] == "funds"
                else f"通话 {len(events)} 次 · {esc(L.duration_text(sum(e['duration'] or 0 for e in events)))}"
            )
            + "</div>",
            f"<div style='color:{MUTED}'>{esc(events[0]['time'][:10])} 至 {esc(events[-1]['time'][:10])}</div><hr><b>最近 5 次</b><br>",
        ]
        for e in events[-5:]:
            parts.append(f"{esc(e['time'][:16])}　{esc(L.value_text(e))}<br>")
        self.shell.evidence.show_text("所选关系", parts, [("显示全部往来", self.clear_filter)])


class TracePage(QWidget):
    key = "trace"

    def __init__(self, shell):
        super().__init__()
        self.shell, self.ws = shell, shell.ws
        root = QHBoxLayout(self)
        root.setContentsMargins(18, 14, 16, 12)
        root.setSpacing(14)
        form, fl = card(margins=(18, 16, 18, 16), spacing=10)
        form.setFixedWidth(300)
        fl.addWidget(lab("资金路径", "h1"))
        fl.addWidget(lab("从一个账户或一笔存款出发，按时间先后一步步追踪。", "muted", True))
        fl.addSpacing(6)
        fl.addWidget(lab("从哪里开始"))
        self.start = QComboBox()
        self.start.setEditable(True)
        for p in self.ws.people:
            self.start.addItem(p, "p:" + p)
        for k in sorted({e["src"] for e in self.ws.events if e["src"].startswith("c:现金存入")}):
            self.start.addItem(f"现金存入 · {k.split(':', 2)[2]}", k)
        fl.addWidget(self.start)
        fl.addWidget(lab("要查什么"))
        seg = QHBoxLayout()
        seg.setSpacing(0)
        self.down = btn("钱去了哪里", name="seg")
        self.up = btn("钱从哪里来", name="seg")
        group = QButtonGroup(self)
        for b in (self.down, self.up):
            b.setCheckable(True)
            group.addButton(b)
            seg.addWidget(b)
        self.down.setChecked(True)
        fl.addLayout(seg)
        fl.addWidget(lab("相邻两步最多间隔"))
        self.window = QComboBox()
        for text, h in (("6 小时", 6), ("24 小时", 24), ("3 天", 72), ("7 天", 168)):
            self.window.addItem(text, h)
        self.window.setCurrentIndex(1)
        fl.addWidget(self.window)
        fl.addWidget(lab("只看金额不少于"))
        self.min_amount = QComboBox()
        for text, v in (("1 千元", 1000), ("1 万元", 10000), ("10 万元", 100000), ("50 万元", 500000)):
            self.min_amount.addItem(text, v)
        self.min_amount.setCurrentIndex(2)
        fl.addWidget(self.min_amount)
        fl.addWidget(lab("最多追几步"))
        self.hops = QSpinBox()
        self.hops.setRange(1, 10)
        self.hops.setValue(6)
        self.hops.setSuffix(" 步")
        fl.addWidget(self.hops)
        fl.addSpacing(6)
        fl.addWidget(btn("开始追踪", self.run, "primary"))
        fl.addStretch()
        fl.addWidget(
            lab(
                "每一步都必须发生在上一步之后（查来源时则在之前），同一条路径不会重复经过同一个账户。现金存取、手续费等没有对方账户的交易是路径的终点。",
                "muted",
                True,
            )
        )
        root.addWidget(form)
        centre = QVBoxLayout()
        centre.setSpacing(10)
        gcard, gl = card(margins=(12, 10, 12, 8), spacing=4)
        self.title = lab("", "h2")
        gl.addWidget(self.title)
        self.graph = NetworkView(self.ws)
        self.graph.setStyleSheet("QGraphicsView{border:0;}")
        self.graph.empty_text = "选择起点后点击“开始追踪”"
        self.graph.set_network(dict(nodes=[], edges=[]))
        self.graph.edgeClicked.connect(
            lambda e: self.shell.evidence.show_event(self.ws.event_by_id[e["ids"][0]])
        )
        gl.addWidget(self.graph, 1)
        centre.addWidget(gcard, 3)
        pcard, self.paths_layout = card(margins=(16, 12, 16, 12), spacing=8)
        self.paths_title = lab("资金路径", "h2")
        self.paths_layout.addWidget(self.paths_title)
        self.path_list = QListWidget()
        self.path_list.setStyleSheet(
            "QListWidget{border:0;} QListWidget::item{border-bottom:1px solid #edf1f5;padding:10px 6px;} QListWidget::item:selected{background:#e3f1fc;color:#263b50;}"
        )
        self.path_list.currentRowChanged.connect(self.path_selected)
        self.paths_layout.addWidget(self.path_list)
        centre.addWidget(pcard, 2)
        root.addLayout(centre, 1)
        self.evidence_slot = QVBoxLayout()
        root.addLayout(self.evidence_slot)
        self.result = None

    def configure(self, key, direction):
        i = self.start.findData(key)
        if i < 0:
            self.start.addItem(self.ws.label(key), key)
            i = self.start.count() - 1
        self.start.setCurrentIndex(i)
        (self.down if direction == "down" else self.up).setChecked(True)
        self.run()

    def run(self):
        key = self.start.currentData()
        direction = "down" if self.down.isChecked() else "up"
        r = A.trace(
            self.ws,
            key,
            direction,
            self.hops.value(),
            self.window.currentData(),
            self.min_amount.currentData(),
        )
        self.result = r
        events = [self.ws.event_by_id[i] for i in r["events"]]
        edges = A.aggregate(events)
        nodes = {
            k: dict(
                key=k,
                label=self.ws.label(k),
                kind=__import__("entities").node_kind(k),
                level=h,
                calls=0,
                amount=Decimal(0),
                ids=[],
            )
            for k, h in r["hops"].items()
        }
        for e in edges.values():
            for k in (e["src"], e["dst"]):
                nodes[k]["amount"] += e["amount"]
        hops = r["hops"] if direction == "down" else {k: -v for k, v in r["hops"].items()}
        self.graph.empty_text = "没有找到符合条件的资金流向。可以放宽间隔时间或降低金额。"
        self.graph.set_network(dict(nodes=list(nodes.values()), edges=list(edges.values())), "layered", hops)
        word = "去向" if direction == "down" else "来源"
        self.title.setText(f"{self.ws.label(key)} 的资金{word}")
        self.paths_title.setText(
            f"找到 {len(r['paths'])} 条资金路径" + ("（结果较多，已截断）" if r["truncated"] else "")
        )
        self.path_list.clear()
        for i, p in enumerate(r["paths"], 1):
            es = [self.ws.event_by_id[x] for x in p["path"]]
            steps = "  →  ".join(p["chain"].split(" → "))
            meta = f"{len(es)} 步 · {es[0]['time'][5:16]} 至 {es[-1]['time'][5:16]} · 首笔 {L.wan(es[0]['amount'])}，末笔 {L.wan(es[-1]['amount'])}"
            warn = sum(bool(L.event_hints(self.ws, e)) for e in es)
            it = QListWidgetItem(f"路径 {i}　{steps}\n{meta}" + (f" · ⚠ {warn} 步需要核对" if warn else ""))
            it.setData(Qt.UserRole, p)
            self.path_list.addItem(it)
        if r["paths"]:
            self.path_list.setCurrentRow(0)

    def refresh(self):
        if self.path_list.currentRow() >= 0:
            self.path_selected(self.path_list.currentRow())
        else:
            self.shell.evidence.show_text(
                "资金路径",
                [
                    "<p>在左侧选择起点和条件，点击<b>开始追踪</b>。</p>",
                    f"<p style='color:{MUTED}'>也可以在首页的重点线索、联合分析的右侧面板中直接点“追踪这笔钱”。</p>",
                ],
            )

    def path_selected(self, i):
        if i < 0 or not self.result:
            return
        p = self.path_list.item(i).data(Qt.UserRole)
        es = [self.ws.event_by_id[x] for x in p["path"]]
        self.graph.highlight({k for e in es for k in (e["src"], e["dst"])}, p["path"])
        esc = html.escape
        parts = [f"<div style='font-size:18px;font-weight:600'>路径 {i + 1} · {len(es)} 步</div><br>"]
        for n, e in enumerate(es, 1):
            hint = L.event_hints(self.ws, e)
            parts.append(
                f"<p style='margin:0 0 10px 0'><b>{n}. {esc(self.ws.label(e['src']))} → {esc(self.ws.label(e['dst']))}</b><br>"
                f"<span style='color:{theme.FUNDS};font-weight:600'>{esc(L.wan(e['amount']))}</span>　"
                f"<span style='color:{MUTED}'>{esc(e['time'][5:16])}</span>"
                + (f"<br><span style='color:{AMBER}'>⚠ {esc('；'.join(hint))}</span>" if hint else "")
                + "</p>"
            )
        self.shell.evidence.show_text(
            "所选路径",
            parts,
            [
                (
                    "查看每一步的原始记录",
                    lambda: EvidenceDialog(
                        self.ws, [r for e in es for r in self.ws.records_of(e)], "资金路径原始记录", self
                    ).exec(),
                ),
                (
                    "从终点继续追踪",
                    lambda: self.configure(
                        es[-1]["dst"] if self.down.isChecked() else es[-1]["src"],
                        "down" if self.down.isChecked() else "up",
                    ),
                ),
            ],
        )


class CleaningPage(QWidget):
    key = "cleaning"

    def __init__(self, shell):
        super().__init__()
        self.shell, self.ws = shell, shell.ws
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 16, 12)
        root.setSpacing(12)
        result = importer.cleaning_result(self.ws.records)
        self.changes = {}
        by_src = {(r["path"], r["sheet"], r["row"]): r for r in self.ws.records}
        rid = {c["id"]: by_src.get((c["path"], c["sheet"], c["row"])) for c in result["records"]}
        for c in result["changes"]:
            r = rid.get(c["record_id"])
            if r:
                self.changes.setdefault(r["id"], []).append(c)
        s = self.ws.summary()
        root.addWidget(
            self.steps(
                [
                    ("1", "导入数据", f"{s['files']} 份文件 · {s['records']:,} 条", "done"),
                    ("2", "自动规范化", f"{len(result['changes']):,} 处格式已统一", "done"),
                    ("3", "核对疑点", f"{self.shell.to_check} 条需要人工确认", "current"),
                    ("4", "导出结果", "Excel 五张表 / CSV", "next"),
                ]
            )
        )
        body = QHBoxLayout()
        body.setSpacing(12)
        fcard, fl = card(margins=(10, 12, 10, 12), spacing=6)
        fcard.setFixedWidth(280)
        fl.addWidget(lab("问题类型", "h2"))
        self.filters = QListWidget()
        self.filters.setStyleSheet(
            "QListWidget{border:0;} QListWidget::item{padding:8px 6px;} QListWidget::item:selected{background:#e3f1fc;color:#263b50;}"
        )
        self.filters.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.filters.currentRowChanged.connect(self.apply_filter)
        fl.addWidget(self.filters, 1)
        body.addWidget(fcard)
        self.table = DataTable(title="待确认记录")
        self.table.selected.connect(self.show_record)
        self.table.activated.connect(lambda r: EvidenceDialog(self.ws, [r], "原始字段", self).exec())
        body.addWidget(self.table, 1)
        self.evidence_slot = QVBoxLayout()
        body.addLayout(self.evidence_slot)
        root.addLayout(body, 1)
        self.groups = [("全部待确认", lambda r: bool(L.record_hints(r)))]
        plain = {}
        for r in self.ws.records:
            for h in L.record_hints(r):
                plain[h] = plain.get(h, 0) + 1
        for h, _ in sorted(plain.items(), key=lambda kv: -kv[1]):
            self.groups.append((h, (lambda h: lambda r: h in L.record_hints(r))(h)))
        self.groups.append(
            ("已自动规范化（无需处理）", lambda r: r["id"] in self.changes and not L.record_hints(r))
        )
        for name, fn in self.groups:
            n = sum(1 for r in self.ws.records if fn(r))
            self.filters.addItem(f"{name}　{n:,}")
        self.filters.setCurrentRow(0)

    def steps(self, items):
        bar, lay = card(QHBoxLayout, margins=(18, 12, 18, 12), spacing=10)
        for i, (num, title, sub, state) in enumerate(items):
            dot = lab("✓" if state == "done" else num)
            dot.setAlignment(Qt.AlignCenter)
            dot.setFixedSize(30, 30)
            color = theme.FUNDS if state == "done" else BLUE if state == "current" else "#b8c4cf"
            dot.setStyleSheet(
                f"border-radius:15px;background:{color if state != 'next' else 'white'};color:{'white' if state != 'next' else color};border:2px solid {color};font-weight:600;"
            )
            lay.addWidget(dot)
            text = QVBoxLayout()
            text.setSpacing(0)
            t = lab(title)
            t.setStyleSheet(
                f"font-weight:600;font-size:15px;background:transparent;color:{INK if state != 'next' else MUTED};"
            )
            text.addWidget(t)
            text.addWidget(lab(sub, "muted"))
            lay.addLayout(text)
            if state == "next":
                lay.addWidget(btn("导出…", self.export, "primary"))
            if i < len(items) - 1:
                line = QFrame()
                line.setFixedHeight(2)
                line.setStyleSheet(f"background:{'#9fd3b4' if state == 'done' else '#dce5ed'};")
                lay.addWidget(line, 1)
        return bar

    def apply_filter(self, i):
        if i < 0:
            return
        name, fn = self.groups[i]
        rows = [r for r in self.ws.records if fn(r)]
        cols = [
            ("人物", lambda r: r["owner"]),
            ("来源", lambda r: f"{r['file']} · 第 {r['row']} 行"),
            ("时间", lambda r: r["time"][:16] or "缺少时间"),
            (
                "内容",
                lambda r: (
                    ("通话 " + L.duration_text(r["duration"]))
                    if r["kind"] == "calls"
                    else ((r.get("raw_direction") or "") + " " + (L.yuan(r.get("amount"))))
                ),
            ),
            ("需要注意", lambda r: "；".join(L.record_hints(r)) or "已规范化"),
        ]
        self.table.title.setText(name)
        self.table.set_rows(rows, cols, widths=[80, 230, 130, 220, 260])
        self.table.select_first()

    def refresh(self):
        self.show_record(self.table.current() or (self.table.rows() or [None])[0])

    def show_record(self, r):
        if not r:
            return
        esc = html.escape
        parts = [
            f"<div style='font-size:18px;font-weight:600'>{esc(r['owner'])} · 第 {r['row']} 行</div><div style='color:{MUTED}'>{esc(r['file'])}</div>"
        ]
        for h in L.record_hints(r):
            parts.append(
                f"<p style='color:{AMBER};margin:8px 0 2px 0'><b>⚠ {esc(h)}</b></p><p style='margin:0'>{esc(ADVICE.get(h, ''))}</p>"
            )
        changes = self.changes.get(r["id"], [])
        if changes:
            parts.append("<hr><b>自动规范化</b><table cellspacing=0 cellpadding=4 style='margin-top:6px'>")
            parts.append(f"<tr style='color:{MUTED}'><td>字段</td><td>原始值</td><td>规范化后</td></tr>")
            for c in changes:
                parts.append(
                    f"<tr><td>{esc(c['field'])}</td><td style='color:{MUTED}'>{esc(str(c['before']))}</td><td><b>{esc(str(c['after']))}</b></td></tr>"
                )
            parts.append("</table>")
        for n in r.get("notes", []):
            parts.append(f"<p style='color:{MUTED}'>ℹ {esc(n)}</p>")
        self.shell.evidence.show_text(
            "所选记录",
            parts,
            [("展开全部原始字段", lambda: EvidenceDialog(self.ws, [r], "原始字段", self).exec())],
        )

    def export(self):
        from cleaning_ui import ExportDialog

        ExportDialog(importer.cleaning_result(self.ws.records), self).exec()


ADVICE = {
    "没有对方账户/号码": "源表这一行没有对方账号或号码。如果不是现金、手续费类交易，请向数据提供方核实。",
    "卡号不完整（Excel 截断）": "Excel 把长卡号存成了数字，末尾几位已丢失。请向数据提供方索取文本格式的原件；本程序不会猜测缺失的数字。",
    "收付方向不明": "无法判断是收款还是付款。如果这个格式用正负号表示方向，可在导入时选择“按金额符号”。",
    "星期与日期不符": "原文写的星期几与日期对不上，日期已保留。建议对照原始导出文件，确认这一行是否被手工修改过。",
    "金额格式异常": "千分位逗号的位置不对，无法确定金额，标准金额留空。请对照原件确认。",
    "金额为负数": "金额带负号。方向已按方向列处理，符号未改动。",
    "缺少时间": "这一行没有交易时间，不进入时间分布和时间筛选。可能是导出时被截断的残行。",
    "未写币种": "没有币种，不会自动补成人民币；金额统计时单独处理。",
}


class ChartsPage(QWidget):
    key = "charts"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        from chart_ui import ChartPanel

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.panel = ChartPanel(
            shell.ws.records,
            embedded=False,
            on_raw=lambda r: EvidenceDialog(shell.ws, [r], "原始字段", self).exec(),
        )
        self.panel.sidebar.hide()
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        for b in self.panel.nav.values():
            b.setObjectName("charttab")
            b.setText(b.text().split("   ", 1)[-1])
            tabs.addWidget(b)
        tabs.addStretch()
        self.panel.main_layout.insertLayout(0, tabs)
        lay.addWidget(self.panel)

    def refresh(self):
        if self.shell.person:
            i = self.panel.person.findData(self.shell.person)
            if i >= 0:
                self.panel.person.setCurrentIndex(i)


# ====================================================================== shell


class Shell(QMainWindow):
    TABS = [
        ("start", "首页"),
        ("joint", "联合分析"),
        ("trace", "资金路径"),
        ("cleaning", "数据清洗"),
        ("charts", "数据可视化"),
    ]

    def __init__(self, ws=None):
        super().__init__()
        self.setWindowTitle("通联资金分析工作台")
        self.resize(1600, 960)
        self.ws = ws or Workspace()
        self.leads = L.all_leads(self.ws)
        self.to_check = sum(bool(L.record_hints(r)) for r in self.ws.records)
        counts = {p: len(self.ws.query_events(p)) for p in self.ws.people}
        self.person = max(counts, key=counts.get) if counts else ""
        root = QWidget()
        root.setObjectName("plane")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = QWidget()
        header.setObjectName("header")
        header.setFixedHeight(60)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(22, 0, 18, 0)
        hl.setSpacing(0)
        hl.addWidget(lab("通联资金分析工作台", "brand"))
        hl.addSpacing(36)
        self.tabs = {}
        for key, text in self.TABS:
            b = btn(text, lambda checked=False, k=key: self.go(k), "tab")
            b.setCheckable(True)
            self.tabs[key] = b
            hl.addWidget(b)
        hl.addStretch()
        hl.addWidget(btn("导入数据", self.import_files, "headeraction"))
        hl.addSpacing(8)
        hl.addWidget(btn("导出报告", self.export_report, "headeraction"))
        hl.addSpacing(8)
        more = QToolButton()
        more.setText("更多 ▾")
        more.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(more)
        m.addAction("保存分析快照")
        m.addAction("打开分析快照…")
        m.addSeparator()
        m.addAction("颜色、符号与快捷键")
        more.setMenu(m)
        hl.addWidget(more)
        outer.addWidget(header)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.evidence = EvidencePanel(self)
        self.pages = {}
        for cls in (StartPage, JointPage, TracePage, CleaningPage, ChartsPage):
            page = cls(self)
            self.pages[cls.key] = page
            self.stack.addWidget(page)
        outer.addLayout(body, 1)
        self.statusBar().showMessage("原始文件只读 · 所有结果都能回溯到源文件和行号")
        self.go("start")

    def go(self, key):
        page = self.pages[key]
        for k, b in self.tabs.items():
            b.setChecked(k == key)
        slot = getattr(page, "evidence_slot", None)
        if slot is not None:
            slot.addWidget(self.evidence)
            self.evidence.show()
        else:
            self.evidence.hide()
        self.stack.setCurrentWidget(page)
        if hasattr(page, "refresh"):
            page.refresh()

    def set_person(self, name):
        if name and name != self.person:
            self.person = name
            joint = self.pages["joint"]
            joint.window, joint.filter = None, None
            joint.chip.hide()
        if self.stack.currentWidget() is self.pages["joint"]:
            self.pages["joint"].refresh()

    def open_person(self, name):
        self.person = name or self.person
        joint = self.pages["joint"]
        joint.window, joint.filter = None, None
        joint.chip.hide()
        self.go("joint")

    def open_trace(self, key, direction):
        self.go("trace")
        self.pages["trace"].configure(key, direction)

    def open_lead(self, lead):
        kind, arg = lead["action"]
        if kind == "trace":
            self.open_trace(arg, "down")
        else:
            self.open_person(arg)
            self.pages["joint"].open_lead(lead)

    def warn(self, title, text):
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning(self, title, text)

    def import_files(self):
        """Same import dialog (column mapping, templates, error messages) as the current version."""
        from pathlib import Path

        from PySide6.QtWidgets import QDialog, QFileDialog

        from pages_data import ImportDialog

        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择话单或银行流水 Excel", str(Path.home()), "Excel 工作簿 (*.xlsx)"
        )
        if not paths:
            return
        try:
            d = ImportDialog(paths, self)
        except Exception as error:
            self.warn("无法导入", f"所选文件都无法读取，工作区未改变。\n\n{error}")
            return
        if d.exec() != QDialog.Accepted:
            return
        try:
            n = self.ws.import_inspections(d.results())
        except Exception as error:
            self.warn("导入失败", f"导入过程中出错，工作区未改变。\n\n{error}")
            return
        self.leads = L.all_leads(self.ws)
        self.statusBar().showMessage(f"已导入 {n:,} 条记录；重新打开页面即可看到新数据", 10000)

    def export_report(self):
        """Same printable HTML report as the current version, centred on the current person."""
        from datetime import datetime as dt

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        import report
        from app_paths import writable_dir

        a, b = self.ws.date_span()
        scope = dict(person=self.person, start=a, end=b, kinds=["calls", "funds"])
        images = [("关系图", report.png_data(self.pages["joint"].graph))]
        path = writable_dir("报告导出") / f"分析报告_{dt.now():%Y%m%d_%H%M%S}.html"
        path.write_text(
            report.build(self.ws, scope, images, "", self.pages["trace"].result), encoding="utf-8"
        )
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.statusBar().showMessage(f"报告已导出：{path}", 10000)


def main():
    import sys

    from PySide6.QtGui import QFontDatabase

    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    for p in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"]:
        QFontDatabase.addApplicationFont(p)
    app.setFont(QFont(theme.FONT, 10))
    app.setStyleSheet(STYLE)
    w = Shell()
    w.showMaximized()
    return app.exec()
