"""Time-based views: event timeline with lanes, a simple line chart and a station strip chart."""

import math
from datetime import datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

import theme

STEPS = [
    (60, "%H:%M"),
    (300, "%H:%M"),
    (900, "%H:%M"),
    (1800, "%H:%M"),
    (3600, "%H:%M"),
    (3 * 3600, "%m-%d %H:%M"),
    (6 * 3600, "%m-%d %H:%M"),
    (86400, "%m-%d"),
    (2 * 86400, "%m-%d"),
    (7 * 86400, "%m-%d"),
    (30 * 86400, "%Y-%m"),
    (91 * 86400, "%Y-%m"),
    (182 * 86400, "%Y-%m"),
    (365 * 86400, "%Y"),
]


def stamp(t):
    return datetime.strptime(t, "%Y-%m-%d %H:%M:%S").timestamp()


def ticks(lo, hi, target=8):
    span = max(hi - lo, 1)
    step, fmt = next(((s, f) for s, f in STEPS if span / s <= target), STEPS[-1])
    if step >= 30 * 86400:
        d = datetime.fromtimestamp(lo).replace(day=1, hour=0, minute=0, second=0)
        months = max(1, round(step / (30 * 86400)))
        out = []
        while d.timestamp() <= hi:
            if d.timestamp() >= lo:
                out.append((d.timestamp(), d.strftime(fmt)))
            m = d.month - 1 + months
            d = d.replace(year=d.year + m // 12, month=m % 12 + 1)
        return out, fmt
    base = datetime.fromtimestamp(lo)
    if step >= 86400:
        base = base.replace(hour=0, minute=0, second=0)
    else:
        base = base.replace(minute=0, second=0)
    t = base.timestamp()
    out = []
    while t <= hi:
        if t >= lo:
            out.append((t, datetime.fromtimestamp(t).strftime(fmt)))
        t += step
    return out, fmt


class EventTimeline(QWidget):
    """Lanes of events over time. Click a mark to select it, drag horizontally to pick a time range."""

    picked = Signal(str)
    rangePicked = Signal(str, str)

    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.setMinimumHeight(130)
        self.setMouseTracking(True)
        self.events, self.lanes, self.selected = [], [], set()
        self.lo, self.hi = 0, 1
        self.hits = []
        self.drag = None
        self.left = 96

    def set_events(self, events, lanes="kind", start="", end="", selected=()):
        """lanes: "kind" (通信/资金) or a list of person names (one lane per person)."""
        self.events = [e for e in events if e["time"]]
        self.selected = set(selected)
        if lanes == "kind":
            self.lanes = [("calls", "通信"), ("funds", "资金")]
            self.lane_of = lambda e: [e["kind"]]
        else:
            self.lanes = [("p:" + p, p) for p in lanes]
            keys = {k for k, _ in self.lanes}
            self.lane_of = lambda e: [k for k in (e["src"], e["dst"]) if k in keys]
        times = [stamp(e["time"]) for e in self.events]
        if start and end:
            self.lo = stamp(start if len(start) > 10 else start + " 00:00:00")
            self.hi = stamp(end if len(end) > 10 else end + " 23:59:59")
        if times:
            lo, hi = min(times), max(times)
            if not (start and end) or (hi - lo) < (self.hi - self.lo) * 0.25:
                pad = max(60, (hi - lo) * 0.04)
                self.lo, self.hi = lo - pad, hi + pad
        self.setMinimumHeight(60 + 34 * len(self.lanes))
        self.update()

    def x(self, t):
        return self.left + (t - self.lo) / max(1, self.hi - self.lo) * (self.width() - self.left - 20)

    def t_at(self, x):
        return self.lo + (x - self.left) / max(1, self.width() - self.left - 20) * (self.hi - self.lo)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        p.setFont(QFont(theme.FONT, 8))
        top, lane_h = 28, 34
        bottom = top + lane_h * len(self.lanes)
        tks, _ = ticks(self.lo, self.hi, max(3, (self.width() - self.left) // 110))
        for t, s in tks:
            x = self.x(t)
            p.setPen(QPen(QColor(theme.GRID), 1))
            p.drawLine(QPointF(x, top - 4), QPointF(x, bottom))
            p.setPen(QColor(theme.INK_2))
            p.drawText(QRectF(x - 50, 4, 100, 18), Qt.AlignCenter, s)
        self.hits = []
        if not self.events:
            p.setPen(QColor(theme.INK_2))
            p.drawText(self.rect(), Qt.AlignCenter, "当前范围没有事件")
            return
        dense = len(self.events) > 600
        for li, (key, name) in enumerate(self.lanes):
            y = top + lane_h * li + lane_h / 2
            p.setPen(QColor(theme.INK))
            p.drawText(QRectF(6, y - 10, self.left - 12, 20), Qt.AlignRight | Qt.AlignVCenter, name)
            p.setPen(QPen(QColor(theme.GRID), 1))
            p.drawLine(QPointF(self.left, y), QPointF(self.width() - 20, y))
        for e in self.events:
            t = stamp(e["time"])
            if not (self.lo <= t <= self.hi):
                continue
            x = self.x(t)
            for key in self.lane_of(e):
                li = next((i for i, (k, _) in enumerate(self.lanes) if k == key), None)
                if li is None:
                    continue
                y = top + lane_h * li + lane_h / 2
                c = QColor(theme.KIND_COLOR[e["kind"]])
                if dense:
                    c.setAlpha(150)
                    p.setPen(QPen(c, 1.2))
                    off = -7 if e["kind"] == "calls" else 1
                    p.drawLine(QPointF(x, y + off), QPointF(x, y + off + 6))
                else:
                    p.setPen(QPen(QColor("white"), 1.5))
                    p.setBrush(c)
                    if e["kind"] == "calls":
                        p.drawEllipse(QPointF(x, y), 4.5, 4.5)
                    else:
                        p.drawRect(QRectF(x - 4.5, y - 4.5, 9, 9))
                if e["issues"] and not dense:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(QColor(theme.WARN), 1.6))
                    p.drawEllipse(QPointF(x, y), 8, 8)
                if e["id"] in self.selected:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(QColor(theme.INK), 2))
                    p.drawEllipse(QPointF(x, y), 10, 10)
                self.hits.append((x, y, e))
        # legend
        p.setPen(QColor(theme.INK_2))
        lx = self.width() - 300
        p.setBrush(QColor(theme.CALLS))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(lx, bottom + 14), 4, 4)
        p.setBrush(QColor(theme.FUNDS))
        p.drawRect(QRectF(lx + 46, bottom + 10, 8, 8))
        p.setPen(QPen(QColor(theme.WARN), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(lx + 102, bottom + 14), 6, 6)
        p.setPen(QColor(theme.INK_2))
        p.drawText(QPointF(lx + 8, bottom + 18), "通信")
        p.drawText(QPointF(lx + 58, bottom + 18), "资金")
        p.drawText(QPointF(lx + 112, bottom + 18), "需核对   拖动可选时间段")
        if self.drag and abs(self.drag[1] - self.drag[0]) > 4:
            a, b = sorted(self.drag)
            p.fillRect(QRectF(a, top - 4, b - a, bottom - top + 4), QColor(37, 125, 224, 40))

    def sizeHint(self):
        from PySide6.QtCore import QSize

        return QSize(600, 60 + 34 * max(2, len(self.lanes)) + 14)

    def nearest(self, pos):
        best = min(self.hits, key=lambda h: math.hypot(h[0] - pos.x(), h[1] - pos.y()), default=None)
        if best and math.hypot(best[0] - pos.x(), best[1] - pos.y()) < 12:
            return best[2]
        return None

    def mousePressEvent(self, e):
        self.drag = [e.position().x(), e.position().x()]

    def mouseMoveEvent(self, e):
        if self.drag:
            self.drag[1] = e.position().x()
            self.update()
            return
        ev = self.nearest(e.position())
        if ev:
            v = f"{ev['duration']} 秒" if ev["kind"] == "calls" else f"{ev['amount']} {ev['currency']}"
            QToolTip.showText(
                e.globalPosition().toPoint(),
                theme.tip(
                    f"{ev['time']}\n{self.ws.label(ev['src'])} → {self.ws.label(ev['dst'])}\n{v}\n{ev['status']}"
                ),
                self,
            )
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, e):
        drag, self.drag = self.drag, None
        self.update()
        if not drag:
            return
        if abs(drag[1] - drag[0]) > 10:
            a, b = sorted(drag)
            fmt = "%Y-%m-%d %H:%M:%S"
            self.rangePicked.emit(
                datetime.fromtimestamp(self.t_at(a)).strftime(fmt),
                datetime.fromtimestamp(self.t_at(b)).strftime(fmt),
            )
        else:
            ev = self.nearest(e.position())
            if ev:
                self.picked.emit(ev["id"])


class LineChart(QWidget):
    """Single-series line over time with hover readout (used for account balance)."""

    picked = Signal(str)

    def __init__(self, title="", unit="元"):
        super().__init__()
        self.title, self.unit = title, unit
        self.points = []
        self.setMinimumHeight(220)
        self.setMouseTracking(True)

    def set_points(self, points, title=None):
        self.points = points
        if title is not None:
            self.title = title
        self.update()

    def box(self):
        return QRectF(80, 40, self.width() - 110, self.height() - 80)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        p.setPen(QColor(theme.INK))
        f = QFont(theme.FONT, 11)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(16, 8, self.width() - 32, 24), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(QFont(theme.FONT, 8))
        if len(self.points) < 2:
            p.setPen(QColor(theme.INK_2))
            p.drawText(self.rect(), Qt.AlignCenter, "该人物账单中没有余额字段或记录不足")
            return
        box = self.box()
        ts = [stamp(t) for t, v, _ in self.points]
        vs = [float(v) for t, v, _ in self.points]
        lo_t, hi_t = min(ts), max(ts)
        hi_v = max(vs) * 1.08 or 1
        lo_v = min(0, min(vs))
        for i in range(5):
            v = lo_v + (hi_v - lo_v) * i / 4
            y = box.bottom() - (v - lo_v) / (hi_v - lo_v) * box.height()
            p.setPen(QPen(QColor(theme.GRID), 1))
            p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            p.setPen(QColor(theme.INK_2))
            p.drawText(
                QRectF(0, y - 9, box.left() - 8, 18),
                Qt.AlignRight | Qt.AlignVCenter,
                f"{v / 10000:,.1f}万" if abs(hi_v) >= 1e5 else f"{v:,.0f}",
            )
        for t, s in ticks(lo_t, hi_t, 7)[0]:
            x = box.left() + (t - lo_t) / max(1, hi_t - lo_t) * box.width()
            p.drawText(QRectF(x - 40, box.bottom() + 6, 80, 16), Qt.AlignCenter, s)
        path = QPainterPath()
        self.hits = []
        for i, (t, v) in enumerate(zip(ts, vs)):
            pt = QPointF(
                box.left() + (t - lo_t) / max(1, hi_t - lo_t) * box.width(),
                box.bottom() - (v - lo_v) / (hi_v - lo_v) * box.height(),
            )
            self.hits.append((pt, i))
            path.lineTo(pt) if i else path.moveTo(pt)
        p.setPen(QPen(QColor(theme.OUT), 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(QColor(theme.INK_2))
        p.drawText(
            QRectF(box.left(), box.bottom() + 24, box.width(), 16),
            Qt.AlignLeft,
            f"单位：{self.unit} · 每个点为账单中一条带余额的记录 · 单击查看来源",
        )

    def mouseMoveEvent(self, e):
        hit = self._hit(e.position())
        if hit is not None:
            t, v, rid = self.points[hit]
            QToolTip.showText(
                e.globalPosition().toPoint(), theme.tip(f"{t}\n余额 {v:,.2f} {self.unit}"), self
            )

    def mousePressEvent(self, e):
        hit = self._hit(e.position())
        if hit is not None:
            self.picked.emit(self.points[hit][2])

    def _hit(self, pos):
        best = min(getattr(self, "hits", []), key=lambda h: abs(h[0].x() - pos.x()), default=None)
        return best[1] if best and abs(best[0].x() - pos.x()) < 8 else None


class StationStrip(QWidget):
    """Which cell served a phone over time: one row per station (most used first)."""

    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.points, self.stations = [], []
        self.setMinimumHeight(240)
        self.setMouseTracking(True)

    def set_track(self, track, limit=14):
        self.stations = [s for s, _ in track["stations"][:limit]]
        keep = set(self.stations)
        self.points = [p for p in track["points"] if p[1] in keep]
        self.other = len(track["stations"]) - len(self.stations)
        self.setMinimumHeight(70 + 22 * max(3, len(self.stations)))
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        p.setFont(QFont(theme.FONT, 8))
        if not self.points:
            p.setPen(QColor(theme.INK_2))
            p.drawText(self.rect(), Qt.AlignCenter, "该人物话单中没有基站（LAC/小区）信息")
            return
        left, top, row = 120, 30, 22
        ts = [stamp(t) for t, *_ in self.points]
        lo, hi = min(ts), max(ts) + 1
        width = self.width() - left - 20
        for t, s in ticks(lo, hi, max(3, width // 110))[0]:
            x = left + (t - lo) / (hi - lo) * width
            p.setPen(QPen(QColor(theme.GRID), 1))
            p.drawLine(QPointF(x, top - 4), QPointF(x, top + row * len(self.stations)))
            p.setPen(QColor(theme.INK_2))
            p.drawText(QRectF(x - 45, 6, 90, 16), Qt.AlignCenter, s)
        for i, s in enumerate(self.stations):
            y = top + row * i + row / 2
            p.setPen(QColor(theme.INK))
            p.drawText(QRectF(4, y - 9, left - 12, 18), Qt.AlignRight | Qt.AlignVCenter, s)
        self.hits = []
        c = QColor(theme.CALLS)
        c.setAlpha(170)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for (t, s, rid, place), tv in zip(self.points, ts):
            x = left + (tv - lo) / (hi - lo) * width
            y = top + row * self.stations.index(s) + row / 2
            p.drawEllipse(QPointF(x, y), 3.5, 3.5)
            self.hits.append((x, y, t, s, rid, place))
        if self.other:
            p.setPen(QColor(theme.INK_2))
            p.drawText(
                QRectF(left, top + row * len(self.stations) + 4, 400, 16),
                Qt.AlignLeft,
                f"另有 {self.other} 个较少出现的基站未显示",
            )

    def _hit(self, pos):
        best = min(
            getattr(self, "hits", []), key=lambda h: math.hypot(h[0] - pos.x(), h[1] - pos.y()), default=None
        )
        return best if best and math.hypot(best[0] - pos.x(), best[1] - pos.y()) < 8 else None

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        if h:
            QToolTip.showText(
                e.globalPosition().toPoint(), theme.tip(f"{h[2]}\n基站 {h[3]}\n通话地 {h[5] or '—'}"), self
            )

    def mousePressEvent(self, e):
        h = self._hit(e.position())
        if h:
            self.picked.emit(h[4])
