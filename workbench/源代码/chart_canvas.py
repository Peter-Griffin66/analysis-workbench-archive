"""Native, resolution-independent chart drawing and source-row hit testing."""

import math
from datetime import datetime
from decimal import Decimal
from PySide6.QtCore import Qt, QRectF, QPointF, Signal, QSize
from PySide6.QtGui import QColor, QPen, QFont, QPainter, QPainterPath, QLinearGradient
from PySide6.QtWidgets import QWidget, QToolTip

import theme

INK = theme.INK
MUTED = theme.INK_2
GRID = theme.GRID
BLUE = theme.OUT  # outgoing
GREEN = theme.IN  # incoming


def fmt(v):
    v = float(v)
    return (
        f"{v/1e8:,.2f}亿"
        if abs(v) >= 1e8
        else (
            f"{v/1e4:,.2f}万"
            if abs(v) >= 1e4
            else f"{v:,.2f}".rstrip("0").rstrip(".") if v % 1 else f"{v:,.0f}"
        )
    )


class ChartCanvas(QWidget):
    picked = Signal(list, str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(290)
        self.setMouseTracking(True)
        self.view = {}
        self.style = "bar"
        self.title = ""
        self.context = ""
        self.person = ""
        self.hits = []
        self.selected = set()
        self.empty_message = ""
        self.setAccessibleName("交互统计图：点击图形查看来源明细")

    def set_view(self, view, style, title, context, person="", empty=""):
        self.view = view
        self.style = style
        self.title = title
        self.context = context
        self.person = person
        self.empty_message = empty
        self.selected = set()
        self.update()

    def text(self, p, x, y, w, h, text, size=10, color=INK, align=Qt.AlignLeft | Qt.AlignVCenter, bold=False):
        p.setFont(QFont("Microsoft YaHei UI", size, QFont.Bold if bold else QFont.Normal))
        p.setPen(QColor(color))
        s = p.fontMetrics().elidedText(str(text), Qt.ElideRight, max(1, int(w)))
        p.drawText(QRectF(x, y, w, h), align, s)

    def hit(self, shape, ids, text, label):
        if ids:
            self.hits.append((shape, ids, text, label))

    def paintEvent(self, event):
        p = QPainter(self)
        self.draw(p, self.width(), self.height())
        p.end()

    def draw(self, p, w, h):
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(QRectF(0, 0, w, h), QColor("white"))
        self.hits = []
        self.text(p, 26, 12, w - 52, 30, self.title, 15, bold=True)
        self.text(p, 26, 43, w - 52, 23, self.context, 9, MUTED)
        if self.empty_message or not self.view.get("items"):
            self.text(
                p,
                0,
                100,
                w,
                h - 150,
                self.empty_message or "当前筛选条件下没有可绘制记录",
                13,
                MUTED,
                Qt.AlignCenter,
            )
            return
        method = getattr(self, "draw_" + self.style)
        method(p, w, h)
        self.text(
            p,
            26,
            h - 25,
            w - 52,
            20,
            "点击图形联动来源明细  ·  悬停查看精确值  ·  统计单位：" + self.view["unit"],
            8,
            MUTED,
        )

    def legend(self, p, w, y=77):
        x = 28
        for s in self.view["legend"]:
            if s.get("empty"):
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(s["color"]))
            p.drawRoundedRect(QRectF(x, y + 4, 9, 9), 2, 2)
            self.text(p, x + 16, y - 1, 80, 20, s["name"], 9, MUTED)
            x += 104

    def axes(self, p, w, h, maximum, left=72, bottom=49):
        box = QRectF(left, 112, w - left - 35, h - 112 - bottom)
        maximum = max(maximum, 1)
        raw_step = maximum / 4
        power = 10 ** math.floor(math.log10(raw_step))
        step = next((n * power for n in [1, 2, 2.5, 5, 10] if n * power >= raw_step), 10 * power)
        if self.view["metric"] == "count":
            step = max(1, math.ceil(step))
        maximum = step * 4
        for i in range(5):
            y = box.bottom() - box.height() * i / 4
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            self.text(
                p, 3, y - 10, left - 13, 20, fmt(maximum * i / 4), 8, MUTED, Qt.AlignRight | Qt.AlignVCenter
            )
        self.text(p, 15, 88, left + 70, 20, self.view["unit"], 8, MUTED)
        return box, maximum

    def trend(self, p, w, h, style):
        self.legend(p, w)
        items = self.view["items"]
        maxval = max((float(v) for i in items for v in i["values"]), default=1) * 1.15
        box, mx = self.axes(p, w, h, maxval)
        n = len(items)
        step = box.width() / max(n, 1)
        for k, i in enumerate(items):
            if (k % max(1, math.ceil(n / 9)) == 0 and (k < n - 2 or n < 3)) or k == n - 1:
                self.text(
                    p,
                    box.left() + step * (k + 0.5) - 40,
                    box.bottom() + 7,
                    80,
                    20,
                    i["label"],
                    8,
                    MUTED,
                    Qt.AlignCenter,
                )
        active = [s for s, series in enumerate(self.view["legend"]) if not series.get("empty")] or [0]
        for s, series in enumerate(self.view["legend"]):
            if s not in active:
                continue
            slot = active.index(s)
            pts = [
                QPointF(
                    box.left() + step * (k + 0.5), box.bottom() - float(i["values"][s]) / mx * box.height()
                )
                for k, i in enumerate(items)
            ]
            if style in ("line", "area") and pts:
                path = QPainterPath(pts[0])
                for pt in pts[1:]:
                    path.lineTo(pt)
                if style == "area":
                    fill = QPainterPath(path)
                    fill.lineTo(QPointF(pts[-1].x(), box.bottom()))
                    fill.lineTo(QPointF(pts[0].x(), box.bottom()))
                    fill.closeSubpath()
                    grad = QLinearGradient(0, box.top(), 0, box.bottom())
                    c = QColor(series["color"])
                    c.setAlpha(90)
                    grad.setColorAt(0, c)
                    c = QColor(series["color"])
                    c.setAlpha(12)
                    grad.setColorAt(1, c)
                    p.fillPath(fill, grad)
                p.setPen(QPen(QColor(series["color"]), 2.3))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            for k, (i, pt) in enumerate(zip(items, pts)):
                val = float(i["values"][s])
                ids = i["series_ids"][s]
                color = QColor(series["color"])
                selected = bool(self.selected.intersection(ids))
                if style == "bar":
                    bw = max(2, step * 0.65 / len(active))
                    rect = QRectF(
                        box.left() + k * step + step * 0.175 + slot * bw,
                        pt.y(),
                        bw - 1,
                        max(0.5, box.bottom() - pt.y()),
                    )
                    p.setPen(QPen(QColor(INK), 2) if selected else Qt.NoPen)
                    p.setBrush(color)
                    p.drawRoundedRect(rect, 2, 2)
                    hit = rect.adjusted(-2, -3, 2, 0)
                else:
                    p.setPen(QPen(color, 2))
                    p.setBrush(QColor("white"))
                    p.drawEllipse(pt, 4.5 if selected else 3, 4.5 if selected else 3)
                    hit = QRectF(pt.x() - 8, pt.y() - 8, 16, 16)
                self.hit(
                    hit,
                    ids,
                    f"{i['label']} · {series['name']}\n{Decimal(i['values'][s]):,f} {self.view['unit']}\n{len(ids)} 条来源记录",
                    i["label"] + " / " + series["name"],
                )

    def draw_bar(self, p, w, h):
        self.trend(p, w, h, "bar")

    def draw_line(self, p, w, h):
        self.trend(p, w, h, "line")

    def draw_area(self, p, w, h):
        self.trend(p, w, h, "area")

    def draw_horizontal(self, p, w, h):
        self.legend(p, w)
        items = self.view["items"]
        mx = max((sum(float(v) for v in i["values"]) for i in items), default=1) or 1
        left = 178
        right = w - 105
        top = 108
        bottom = h - 43
        step = (bottom - top) / max(1, len(items))
        bh = min(21, step * 0.58)
        for j in range(5):
            x = left + (right - left) * j / 4
            p.setPen(QColor(GRID))
            p.drawLine(QPointF(x, top), QPointF(x, bottom))
            self.text(p, x - 36, 85, 72, 20, fmt(mx * j / 4), 8, MUTED, Qt.AlignCenter)
        for k, i in enumerate(items):
            y = top + step * (k + 0.5)
            self.text(p, 22, y - 13, left - 32, 26, i["label"], 9, INK, Qt.AlignRight | Qt.AlignVCenter)
            x = left
            for s, series in enumerate(self.view["legend"]):
                bw = float(i["values"][s]) / mx * (right - left)
                rect = QRectF(x, y - bh / 2, bw, bh)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(series["color"]))
                p.drawRect(rect)
                self.hit(
                    rect.adjusted(0, -3, 0, 3),
                    i["series_ids"][s],
                    f"{i['label']} · {series['name']}\n{Decimal(i['values'][s]):,f} {self.view['unit']}",
                    i["label"] + " / " + series["name"],
                )
                x += bw
            self.text(p, x + 8, y - 11, 95, 22, fmt(sum(float(v) for v in i["values"])), 9, bold=True)
            if self.selected.intersection(i["ids"]):
                p.setPen(QPen(QColor(INK), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(left - 3, y - bh / 2 - 3, x - left + 6, bh + 6), 3, 3)

    def circular(self, p, w, h, donut):
        items = self.view["items"]
        total = sum(sum(float(v) for v in i["values"]) for i in items)
        if not total:
            self.text(p, 0, 100, w, h - 150, "当前指标合计为 0，无可见扇区", 12, MUTED, Qt.AlignCenter)
            return
        diameter = min(h - 132, w * 0.49, 380)
        cx = w * 0.34
        cy = 100 + (h - 135) / 2
        rect = QRectF(cx - diameter / 2, cy - diameter / 2, diameter, diameter)
        angle = 90
        for k, i in enumerate(items):
            val = sum(float(v) for v in i["values"])
            span = val / total * 360
            si = next((s for s, v in enumerate(i["values"]) if float(v)), 0)
            color = self.view["legend"][si]["color"]
            path = QPainterPath(QPointF(cx, cy))
            path.arcTo(rect, angle, -span)
            path.closeSubpath()
            p.setBrush(QColor(color))
            p.setPen(QPen(QColor("white"), 3))
            p.drawPath(path)
            if donut:
                hole = QPainterPath()
                hole.addEllipse(QPointF(cx, cy), diameter * 0.32, diameter * 0.32)
                hit = path.subtracted(hole)
            else:
                hit = path
            self.hit(
                hit, i["ids"], f"{i['label']}\n{val:,.2f} {self.view['unit']} · {val/total:.1%}", i["label"]
            )
            x = w * 0.66
            y = cy - len(items) * 35 + k * 70
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x, y + 6, 10, 10), 3, 3)
            self.text(p, x + 20, y, w * 0.3, 24, i["label"], 11)
            self.text(
                p,
                x + 20,
                y + 26,
                w * 0.3,
                28,
                fmt(val) + " " + self.view["unit"] + "   " + f"{val/total:.1%}",
                13,
                color,
                bold=True,
            )
            self.hit(QRectF(x, y, w * 0.31, 60), i["ids"], i["label"] + " " + fmt(val), i["label"])
            angle -= span
        if donut:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("white"))
            p.drawEllipse(QPointF(cx, cy), diameter * 0.32, diameter * 0.32)
            self.text(
                p, cx - diameter * 0.3, cy - 30, diameter * 0.6, 40, fmt(total), 23, INK, Qt.AlignCenter, True
            )
            self.text(
                p,
                cx - diameter * 0.3,
                cy + 12,
                diameter * 0.6,
                24,
                "合计 / " + self.view["unit"],
                10,
                MUTED,
                Qt.AlignCenter,
            )

    def draw_donut(self, p, w, h):
        self.circular(p, w, h, True)

    def draw_pie(self, p, w, h):
        self.circular(p, w, h, False)

    def draw_heat(self, p, w, h):
        items = self.view["items"]
        mx = max((sum(float(v) for v in i["values"]) for i in items), default=1) or 1
        left = 60
        top = 112
        cw = (w - left - 35) / 24
        ch = min((h - 177) / 7, 40)
        for hour in range(24):
            self.text(p, left + hour * cw, top - 27, cw, 22, f"{hour:02}", 8, MUTED, Qt.AlignCenter)
        for day in range(7):
            self.text(p, 14, top + day * ch, 38, ch, "周" + "一二三四五六日"[day], 9, MUTED)
        for i in items:
            v = sum(float(x) for x in i["values"])
            t = (v / mx) ** 0.55 if v else 0
            color = QColor(theme.ramp(t))
            rect = QRectF(left + i["hour"] * cw + 2, top + i["day"] * ch + 2, cw - 4, ch - 4)
            p.setPen(QPen(QColor(INK), 2) if self.selected.intersection(i["ids"]) else Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(rect, 3, 3)
            if v:
                self.text(
                    p,
                    rect.x(),
                    rect.y(),
                    rect.width(),
                    rect.height(),
                    fmt(v),
                    8,
                    "white" if t > 0.6 else "#31668b",
                    Qt.AlignCenter,
                )
            self.hit(
                rect,
                i["ids"],
                f"{i['label']}\n{v:,.2f} {self.view['unit']} · {len(i['ids'])} 条来源",
                i["label"],
            )
        y = top + 7 * ch + 17
        self.text(p, left, y, 340, 22, "按日历星期与小时聚合；颜色越深，数值越高", 9, MUTED)
        for j in range(7):
            t = j / 6
            p.fillRect(
                QRectF(w - 230 + j * 23, y + 4, 20, 10),
                QColor(theme.ramp(t)),
            )
        self.text(p, w - 270, y, 38, 20, "低", 8, MUTED)
        self.text(p, w - 60, y, 30, 20, "高", 8, MUTED)

    def draw_scatter(self, p, w, h):
        self.legend(p, w)
        items = self.view["items"]
        maxv = max((sum(float(v) for v in i["values"]) for i in items), default=1) * 1.1
        box, mx = self.axes(p, w, h, maxv)
        stamps = [datetime.fromisoformat(i["time"]).timestamp() for i in items]
        lo = min(stamps)
        hi = max(stamps)
        span = max(hi - lo, 86400)
        for j in range(5):
            self.text(
                p,
                box.left() + box.width() * j / 4 - 45,
                box.bottom() + 6,
                90,
                22,
                datetime.fromtimestamp(lo + span * j / 4).strftime("%Y-%m-%d"),
                8,
                MUTED,
                Qt.AlignCenter,
            )
        for i, ts in zip(items, stamps):
            v = sum(float(a) for a in i["values"])
            pt = QPointF(box.left() + (ts - lo) / span * box.width(), box.bottom() - v / mx * box.height())
            si = ["in", "out", "unknown"].index(i["direction"])
            color = QColor(self.view["legend"][si]["color"])
            color.setAlpha(150)
            p.setPen(QPen(QColor("white"), 0.7))
            p.setBrush(color)
            radius = 6 if self.selected.intersection(i["ids"]) else 4
            p.drawEllipse(pt, radius, radius)
            self.hit(
                QRectF(pt.x() - 7, pt.y() - 7, 14, 14),
                i["ids"],
                f"{i['label']}\n{v:,.2f} {self.view['unit']}",
                i["label"],
            )

    def draw_sankey(self, p, w, h):
        v = self.view
        inc = v.get("incoming", [])
        out = v.get("outgoing", [])
        a = float(v.get("net_in", 0))
        b = float(v.get("net_out", 0))
        # rows without a counterparty account (cash, fees…) are drawn in grey and never enter the net totals
        inc = [dict(i, grey=False) for i in inc] + [dict(i, grey=True) for i in v.get("unattributed_in", [])]
        out = [dict(i, grey=False) for i in out] + [dict(i, grey=True) for i in v.get("unattributed_out", [])]
        ta = sum(float(i["value"]) for i in inc)
        tb = sum(float(i["value"]) for i in out)
        avail = h - 170
        gap = 13
        if max(ta, tb) <= 0:
            self.text(p, 0, 100, w, h - 150, "可确认对手的净额为 0", 12, MUTED, Qt.AlignCenter)
            return
        scale = min(
            [(avail - gap * (len(items) - 1)) / total for items, total in [(inc, ta), (out, tb)] if total > 0]
        )
        scale = max(scale, 0.000000001)
        cy = 109 + avail / 2
        center = w * 0.5
        left = 192
        right = w - 200
        barw = 13
        ch = max(ta, tb) * scale
        self.text(p, 20, 79, 240, 22, "净流入对手  /  " + fmt(a) + " 元", 10, GREEN, bold=True)
        self.text(
            p,
            w - 280,
            79,
            260,
            22,
            "净流出对手  /  " + fmt(b) + " 元",
            10,
            BLUE,
            Qt.AlignRight | Qt.AlignVCenter,
            True,
        )
        for incoming, items, total, side_color in [(True, inc, ta, GREEN), (False, out, tb, BLUE)]:
            y = cy - (total * scale + max(0, len(items) - 1) * gap) / 2
            center_y = cy - total * scale / 2
            for index, item in enumerate(items):
                color = theme.PSEUDO if item["grey"] else side_color
                thick = float(item["value"]) * scale
                node_x = left if incoming else right
                target_x = center - 17 if incoming else center + 17
                x1 = node_x + barw if incoming else target_x
                x2 = target_x if incoming else node_x
                ya = y if incoming else center_y
                yb = center_y if incoming else y
                path = QPainterPath(QPointF(x1, ya))
                dx = (x2 - x1) * 0.5
                path.cubicTo(x1 + dx, ya, x2 - dx, yb, x2, yb)
                path.lineTo(x2, yb + thick)
                path.cubicTo(x2 - dx, yb + thick, x1 + dx, ya + thick, x1, ya + thick)
                path.closeSubpath()
                fill = QColor(color)
                fill.setAlpha(105 if not self.selected.intersection(item["ids"]) else 185)
                p.fillPath(path, fill)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(color))
                p.drawRoundedRect(QRectF(node_x, y, barw, max(thick, 0.5)), 2, 2)
                tx = 18 if incoming else right + 34
                tw = left - 39 if incoming else w - right - 44
                align = Qt.AlignRight | Qt.AlignVCenter if incoming else Qt.AlignLeft | Qt.AlignVCenter
                slot = avail / max(1, len(items))
                label_y = 109 + slot * (index + 0.5)
                node_y = y + thick / 2
                lx = left - 14 if incoming else right + 27
                leader = QPainterPath(QPointF(node_x if incoming else node_x + barw, node_y))
                leader.lineTo(QPointF(lx, label_y))
                p.setPen(QPen(QColor("#bdcfdc"), 0.8))
                p.drawPath(leader)
                name = item["label"] + ("（不计入净额）" if item["grey"] else "")
                if slot >= 35:
                    self.text(p, tx, label_y - 18, tw, 18, name, 9, INK, align)
                    self.text(p, tx, label_y, tw, 18, fmt(item["value"]) + " 元", 9, INK, align, True)
                else:
                    self.text(p, tx, label_y - 12, tw, 24, name, 9, INK, align)
                self.hit(
                    QRectF(tx, label_y - slot / 2, tw, slot),
                    item["ids"],
                    f"{item['label']}\n净额 {Decimal(item['value']):,f} 元",
                    item["label"],
                )
                self.hit(
                    path,
                    item["ids"],
                    (
                        f"{item['label']}\n{'转入' if incoming else '转出'} {Decimal(item['value']):,f} 元\n无对手账号，{len(item['ids'])} 条来源记录；不计入净额"
                        if item["grey"]
                        else f"{item['label']}\n净{'流入' if incoming else '流出'} {Decimal(item['value']):,f} 元\n包含双方方向 {len(item['ids'])} 条来源记录"
                    ),
                    item["label"] + " / 净" + ("流入" if incoming else "流出"),
                )
                y += thick + gap
                center_y += thick
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#829db7"))
        p.drawRoundedRect(QRectF(center - 17, cy - ch / 2, 34, ch), 4, 4)
        self.text(p, center - 110, cy - ch / 2 - 32, 220, 25, self.person, 12, INK, Qt.AlignCenter, True)
        change = float(v["net_change"])
        self.text(
            p,
            center - 160,
            cy + ch / 2 + 10,
            320,
            25,
            ("净流入差额 " if change >= 0 else "净流出差额 ") + fmt(abs(change)) + " 元",
            10,
            INK,
            Qt.AlignCenter,
            True,
        )

    def mouseMoveEvent(self, event):
        pt = event.position()
        found = next((hit for hit in reversed(self.hits) if hit[0].contains(pt)), None)
        self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
        if found:
            QToolTip.showText(event.globalPosition().toPoint(), theme.tip(found[2]), self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event):
        found = next((hit for hit in reversed(self.hits) if hit[0].contains(event.position())), None)
        if found:
            self.selected = set(found[1])
            self.picked.emit(found[1], found[3])
            self.update()
