"""Network drawing: weighted edges, three layouts, label collision avoidance, zoom and pan."""

import math
import random
from decimal import Decimal

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

import theme
from analysis import money


def short(text, n=14):
    return text if len(text) <= n else text[: n - 1] + "…"


class NodeItem(QGraphicsItem):
    def __init__(self, view, node):
        super().__init__()
        self.view, self.node, self.key = view, node, node["key"]
        kind = node["kind"]
        self.r = {"person": 22, "external": 8, "pseudo": 12, "other": 10}[kind]
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setZValue(2)
        # nodes and their captions keep a constant on-screen size, so labels stay readable when zoomed out
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations)
        self.highlight = False
        self.dim = False
        tip = view.describe(node)
        self.setToolTip(theme.tip(tip))
        self.caption = QGraphicsSimpleTextItem(short(node["label"], 16 if kind == "person" else 14), self)
        f = QFont(theme.FONT, 10 if kind == "person" else 8)
        f.setBold(kind == "person")
        self.caption.setFont(f)
        self.caption.setBrush(QColor(theme.INK if kind in ("person", "pseudo") else theme.INK_2))
        w = self.caption.boundingRect().width()
        self.caption.setPos(-w / 2, self.r + 2)
        self.caption.setVisible(kind in ("person", "pseudo", "other") or view.show_external_labels)

    def boundingRect(self):
        return QRectF(-self.r - 3, -self.r - 3, 2 * self.r + 6, 2 * self.r + 6)

    def paint(self, p, option, widget=None):
        kind = self.node["kind"]
        p.setRenderHint(QPainter.Antialiasing)
        alpha = 70 if self.dim else 255
        ring = QColor(theme.INK if self.highlight else "#7f8c99")
        ring.setAlpha(alpha)
        if kind == "person":
            fill = QColor("#eef5fd")
            fill.setAlpha(alpha)
            p.setBrush(fill)
            p.setPen(QPen(ring, 3 if self.highlight else 1.6))
            p.drawEllipse(QPointF(0, 0), self.r, self.r)
            p.setPen(QColor(theme.ACCENT))
            f = QFont(theme.FONT, 13)
            f.setBold(True)
            p.setFont(f)
            p.drawText(
                QRectF(-self.r, -self.r, 2 * self.r, 2 * self.r), Qt.AlignCenter, self.node["label"][:1]
            )
        elif kind == "pseudo":
            fill = QColor("#eceff2")
            fill.setAlpha(alpha)
            p.setBrush(fill)
            p.setPen(QPen(QColor(theme.PSEUDO), 2 if self.highlight else 1.2))
            p.drawRoundedRect(QRectF(-self.r * 1.4, -self.r * 0.8, self.r * 2.8, self.r * 1.6), 3, 3)
        elif kind == "other":
            p.setBrush(QColor("white"))
            pen = QPen(QColor(theme.PSEUDO), 1.2, Qt.DashLine)
            p.setPen(pen)
            p.drawEllipse(QPointF(0, 0), self.r, self.r)
            p.drawText(QRectF(-self.r, -self.r, 2 * self.r, 2 * self.r), Qt.AlignCenter, "+")
        else:
            fill = QColor("#ffffff")
            p.setBrush(fill)
            p.setPen(QPen(ring, 2.5 if self.highlight else 1.4))
            p.drawEllipse(QPointF(0, 0), self.r, self.r)

    def hoverEnterEvent(self, e):
        self.caption.setVisible(True)
        self.view.hover_node(self.key, True)

    def hoverLeaveEvent(self, e):
        self.caption.setVisible(
            self.node["kind"] in ("person", "pseudo", "other") or self.view.show_external_labels
        )
        self.view.hover_node(self.key, False)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.view.nodeClicked.emit(self.key)
        e.accept()

    def mouseDoubleClickEvent(self, e):
        self.view.nodeActivated.emit(self.key)
        e.accept()

    def contextMenuEvent(self, e):
        self.view.nodeMenu.emit(self.key, e.screenPos())
        e.accept()


class LabelItem(QGraphicsItem):
    """Small text with a white halo; constant on-screen size."""

    def __init__(self, text, color, size=8):
        super().__init__()
        self.text, self.color = text, QColor(color)
        self.font = QFont(theme.FONT, size)
        m = QFontMetricsF(self.font)
        self.w, self.h = m.horizontalAdvance(text) + 6, m.height() + 2
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations)
        self.setZValue(1.5)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def boundingRect(self):
        return QRectF(-self.w / 2, -self.h / 2, self.w, self.h)

    def paint(self, p, option, widget=None):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawRoundedRect(self.boundingRect(), 3, 3)
        p.setPen(self.color)
        p.setFont(self.font)
        p.drawText(self.boundingRect(), Qt.AlignCenter, self.text)


class EdgeItem(QGraphicsPathItem):
    def __init__(self, view, edge, path, width, color, dashed):
        super().__init__(path)
        self.view, self.edge = view, edge
        self.base_width, self.color, self.dashed = width, color, dashed
        self.setZValue(0)
        self.setCursor(Qt.PointingHandCursor)
        self.setAcceptHoverEvents(True)
        self.set_state(False, False)

    def set_state(self, highlight, dim):
        c = QColor(self.color)
        c.setAlpha(40 if dim else 215)
        pen = QPen(c, self.base_width + (2 if highlight else 0))
        pen.setCapStyle(Qt.RoundCap)
        if self.dashed:
            pen.setStyle(Qt.DashLine)
        self.setPen(pen)

    def shape(self):
        s = QPainterPathStroker()
        s.setWidth(max(12, self.base_width + 8))
        return s.createStroke(self.path())

    def hoverEnterEvent(self, e):
        self.set_state(True, False)

    def hoverLeaveEvent(self, e):
        self.view.restyle()

    def mousePressEvent(self, e):
        self.view.edgeClicked.emit(self.edge)
        e.accept()


class NetworkView(QGraphicsView):
    nodeClicked = Signal(str)
    nodeActivated = Signal(str)
    nodeMenu = Signal(str, object)
    edgeClicked = Signal(object)

    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setMinimumHeight(260)
        self.show_external_labels = True
        self.nodes, self.edges, self.positions = {}, [], {}
        self.highlighted = set()
        self.empty_text = "当前条件下没有关系。可扩大日期范围、打开更多图层或降低金额门槛。"

    # ------------------------------------------------------------ public
    def describe(self, node):
        lines = [self.ws.entities.full_label(node["key"])]
        if node["kind"] == "person":
            p = self.ws.entities.persons.get(node["label"])
            if p and p.summary()["alias_note"]:
                lines.append(p.summary()["alias_note"])
        if node.get("calls"):
            lines.append(f"图中通话 {node['calls']} 次")
        if node.get("amount"):
            lines.append(f"图中资金往来 {money(node['amount'])} 元")
        lines.append("单击查看详情 · 双击设为分析对象 · 右键更多操作")
        return "\n".join(lines)

    def set_network(self, net, layout="auto", hops=None):
        sc = self.scene()
        sc.clear()
        self.nodes, self.edges = {}, []
        self.highlighted = set()
        nodes, edges = net["nodes"], net["edges"]
        if not nodes or not edges:
            t = sc.addSimpleText(self.empty_text, QFont(theme.FONT, 11))
            t.setBrush(QColor(theme.INK_2))
            self.fit()
            return
        self.show_external_labels = len(nodes) <= 45
        if layout == "auto":
            layout = "layered" if hops else ("radial" if net.get("center") else "force")
        if layout == "layered":
            pos = layered_layout(nodes, edges, hops or {})
        elif layout == "radial":
            pos = radial_layout(nodes, edges, net.get("center") or nodes[0]["key"])
        else:
            pos = force_layout(nodes, edges)
        self.positions = pos
        maxw = {k: max([weight(e) for e in edges if e["kind"] == k] or [1]) or 1 for k in ("calls", "funds")}
        pair_count = {}
        for e in edges:
            pair = tuple(sorted((e["src"], e["dst"])))
            pair_count[pair] = pair_count.get(pair, 0) + 1
        pair_index = {}
        labels = []
        ranked = sorted(edges, key=lambda e: weight(e) / maxw[e["kind"]], reverse=True)
        top = {id(e) for e in ranked[:8]}
        for e in edges:
            a, b = pos[e["src"]], pos[e["dst"]]
            pair = tuple(sorted((e["src"], e["dst"])))
            idx = pair_index.get(pair, 0)
            pair_index[pair] = idx + 1
            n = pair_count[pair]
            bend = 0 if n == 1 else (idx - (n - 1) / 2) * 30 * (1 if e["src"] == pair[0] else -1)
            path, mid, tip, ux, uy = curve(a, b, bend)
            w = 1.2 + 5.5 * math.sqrt(weight(e) / maxw[e["kind"]])
            dashed = any(
                "身份候选匹配" in self.ws.event_by_id[i]["issues"]
                for i in e["ids"][:50]
                if i in self.ws.event_by_id
            )
            item = EdgeItem(self, e, path, w, theme.KIND_COLOR[e["kind"]], dashed)
            item.setToolTip(theme.tip(edge_tip(self.ws, e)))
            sc.addItem(item)
            if e.get("directed"):
                size = 5 + w * 0.8
                tri = QPolygonF(
                    [
                        QPointF(tip.x() + ux * size, tip.y() + uy * size),
                        QPointF(tip.x() - ux * size - uy * size * 0.6, tip.y() - uy * size + ux * size * 0.6),
                        QPointF(tip.x() - ux * size + uy * size * 0.6, tip.y() - uy * size - ux * size * 0.6),
                    ]
                )
                arrow = sc.addPolygon(tri, QPen(Qt.NoPen), QBrush(QColor(theme.KIND_COLOR[e["kind"]])))
                arrow.setZValue(1)
                item.arrow = arrow
            self.edges.append(item)
            if id(e) in top or e.get("issues"):
                text = edge_short(e)
                if e.get("issues"):
                    text = "⚠ " + text
                labels.append((mid, text, e))
        for key, node in ((n["key"], n) for n in nodes):
            item = NodeItem(self, node)
            item.setPos(pos[key])
            sc.addItem(item)
            self.nodes[key] = item
        self.fit()
        scale = max(self.transform().m11(), 0.9)  # the view usually ends up at least this large after layout
        occupied = []
        for key, it in self.nodes.items():
            r = it.boundingRect()
            c = pos[key]
            occupied.append(
                QRectF(c.x() + r.x() / scale, c.y() + r.y() / scale, r.width() / scale, r.height() / scale)
            )
        for mid, text, e in labels:
            t = LabelItem(text, theme.WARN if e.get("issues") else theme.INK_2)
            w, h = t.w / scale, t.h / scale
            for dx, dy in ((0, 0), (0, -h), (0, h), (w * 0.6, 0), (-w * 0.6, 0), (0, -2 * h), (0, 2 * h)):
                rect = QRectF(mid.x() + dx - w / 2, mid.y() + dy - h / 2, w, h)
                if not any(rect.intersects(o) for o in occupied):
                    t.setPos(rect.center())
                    occupied.append(rect)
                    sc.addItem(t)
                    break
        self.fit()

    def highlight(self, node_keys=(), event_ids=()):
        self.highlighted = set(node_keys)
        self.highlight_events = set(event_ids)
        self.restyle()

    def restyle(self):
        hn = self.highlighted
        he = getattr(self, "highlight_events", set())
        active = bool(hn or he)
        for k, item in self.nodes.items():
            item.highlight = k in hn
            item.dim = (
                active
                and k not in hn
                and not any(
                    k in (e.edge["src"], e.edge["dst"]) and set(e.edge["ids"]) & he for e in self.edges
                )
            )
            item.update()
        for e in self.edges:
            on = bool(set(e.edge["ids"]) & he) or (not he and (e.edge["src"] in hn or e.edge["dst"] in hn))
            e.set_state(on, active and not on)

    def hover_node(self, key, entering):
        if entering:
            for e in self.edges:
                on = key in (e.edge["src"], e.edge["dst"])
                e.set_state(on, not on)
        else:
            self.restyle()

    def fit(self):
        r = self.scene().itemsBoundingRect().adjusted(-40, -30, 40, 40)
        self.setSceneRect(r)
        self.fitInView(r, Qt.KeepAspectRatio)
        if self.transform().m11() > 1.6:
            self.resetTransform()
            self.scale(1.6, 1.6)
            self.centerOn(r.center())

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(f, f)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


# ---------------------------------------------------------------- helpers


def weight(e):
    return float(e["amount"]) if e["kind"] == "funds" else float(e["count"])


def compact(v):
    v = float(v)
    if v >= 1e8:
        return f"{v / 1e8:.1f}亿"
    if v >= 1e5:
        return f"{v / 1e4:,.0f}万"
    if v >= 1e4:
        return f"{v / 1e4:.1f}万"
    return f"{v:,.0f}"


def edge_short(e):
    if e["kind"] == "funds":
        return compact(e["amount"]) + (f" · {e['count']}笔" if e["count"] > 1 else "")
    return f"{e['count']}次"


def edge_tip(ws, e):
    lines = [f"{ws.label(e['src'])} → {ws.label(e['dst'])}  ·  {theme.KIND_NAME[e['kind']]}"]
    if e["kind"] == "funds":
        lines.append(f"金额合计 {Decimal(e['amount']):,.2f} 元 · {e['count']} 笔")
    else:
        lines.append(f"通话 {e['count']} 次 · 合计 {e['duration'] // 60} 分 {e['duration'] % 60} 秒")
    if e.get("first"):
        lines.append(f"{e['first']} 至 {e['last']}")
    if e.get("two_sided"):
        lines.append(f"其中 {e['two_sided']} 条双边匹配")
    if e.get("issues"):
        lines.append(f"⚠ {e['issues']} 条存在核对提示")
    lines.append("单击查看明细")
    return "\n".join(lines)


def curve(a, b, bend):
    """Quadratic curve centre-to-centre (nodes are drawn on top). Returns path, label point, arrow point, direction."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length = math.hypot(dx, dy) or 1
    ux, uy = dx / length, dy / length
    ctrl = QPointF((a.x() + b.x()) / 2 - uy * bend * 2, (a.y() + b.y()) / 2 + ux * bend * 2)
    path = QPainterPath(a)
    path.quadTo(ctrl, b)

    def at(t):
        return QPointF(
            (1 - t) ** 2 * a.x() + 2 * (1 - t) * t * ctrl.x() + t * t * b.x(),
            (1 - t) ** 2 * a.y() + 2 * (1 - t) * t * ctrl.y() + t * t * b.y(),
        )

    tip, before = at(0.62), at(0.58)
    tx, ty = tip.x() - before.x(), tip.y() - before.y()
    tl = math.hypot(tx, ty) or 1
    return path, at(0.42), tip, tx / tl, ty / tl


def radial_layout(nodes, edges, center):
    pos = {center: QPointF(0, 0)}
    by_level = {}
    for n in nodes:
        if n["key"] != center:
            by_level.setdefault(max(1, n["level"]), []).append(n)
    parent = {}
    for e in edges:
        for a, b in ((e["src"], e["dst"]), (e["dst"], e["src"])):
            parent.setdefault(b, a)
    order_rank = {"person": 0, "pseudo": 1, "external": 2, "other": 3}
    angles = {center: 0.0}
    for level in sorted(by_level):
        ring = by_level[level]
        if level == 1:
            ring.sort(key=lambda n: (order_rank[n["kind"]], -float(n["amount"]), -n["calls"]))
            # spread the large nodes (imported people, cash boxes) evenly around the ring
            big = [n for n in ring if n["kind"] in ("person", "pseudo")]
            small = [n for n in ring if n["kind"] not in ("person", "pseudo")]
            count = len(ring)
            slots = [None] * count
            for i, n in enumerate(big):
                slots[round(i * count / len(big)) % count] = n
            rest = iter(small)
            ring = [n if n is not None else next(rest) for n in slots]
            radius = max(230, 34 * count / math.pi)
            for i, n in enumerate(ring):
                a = -math.pi / 2 + 2 * math.pi * i / count
                angles[n["key"]] = a
                pos[n["key"]] = QPointF(radius * math.cos(a), radius * 0.8 * math.sin(a))
        else:
            groups = {}
            for n in ring:
                groups.setdefault(parent.get(n["key"], center), []).append(n)
            radius = max(200, 30 * len(by_level.get(1, [])) / math.pi) + 170 * (level - 1)
            for p, kids in groups.items():
                base = angles.get(p, 0.0)
                spread = min(1.1, 0.16 * len(kids))
                for i, n in enumerate(kids):
                    a = base + (i - (len(kids) - 1) / 2) * (
                        spread / max(1, len(kids) - 1) if len(kids) > 1 else 0
                    )
                    angles[n["key"]] = a
                    pos[n["key"]] = QPointF(radius * math.cos(a), radius * 0.72 * math.sin(a))
    for n in nodes:
        pos.setdefault(n["key"], QPointF(random.uniform(-300, 300), random.uniform(-200, 200)))
    return pos


def force_layout(nodes, edges, iterations=70):
    """Fruchterman–Reingold with imported people seeded on a circle."""
    rnd = random.Random(7)
    keys = [n["key"] for n in nodes]
    kind = {n["key"]: n["kind"] for n in nodes}
    people = [k for k in keys if kind[k] == "person"]
    pos = {}
    for i, k in enumerate(people):
        a = 2 * math.pi * i / max(1, len(people))
        pos[k] = [max(420, 70 * len(people)) * math.cos(a), max(300, 50 * len(people)) * math.sin(a)]
    nbrs = {k: [] for k in keys}
    for e in edges:
        nbrs[e["src"]].append(e["dst"])
        nbrs[e["dst"]].append(e["src"])
    for k in keys:
        if k not in pos:
            anchors = [pos[n] for n in nbrs[k] if n in pos]
            if anchors:
                x = sum(p[0] for p in anchors) / len(anchors) * 1.35
                y = sum(p[1] for p in anchors) / len(anchors) * 1.35
            else:
                x = y = 0
            pos[k] = [x + rnd.uniform(-60, 60), y + rnd.uniform(-60, 60)]
    kk = 95.0  # ideal edge length in screen pixels (nodes are drawn at constant size)
    temp = 120.0
    links = [(e["src"], e["dst"]) for e in edges]
    for _ in range(iterations):
        disp = {k: [0.0, 0.0] for k in keys}
        for i, a in enumerate(keys):
            pa = pos[a]
            for b in keys[i + 1 :]:
                pb = pos[b]
                dx, dy = pa[0] - pb[0], pa[1] - pb[1]
                d2 = dx * dx + dy * dy + 0.01
                f = kk * kk / d2
                disp[a][0] += dx * f
                disp[a][1] += dy * f
                disp[b][0] -= dx * f
                disp[b][1] -= dy * f
        for a, b in links:
            pa, pb = pos[a], pos[b]
            dx, dy = pa[0] - pb[0], pa[1] - pb[1]
            d = math.sqrt(dx * dx + dy * dy) + 0.01
            f = d / kk
            disp[a][0] -= dx * f
            disp[a][1] -= dy * f
            disp[b][0] += dx * f
            disp[b][1] += dy * f
        for k in keys:
            dx, dy = disp[k]
            d = math.sqrt(dx * dx + dy * dy) + 0.01
            step = min(d, temp) * (0.35 if kind[k] == "person" else 1)
            pos[k][0] += dx / d * step
            pos[k][1] += dy / d * step
        temp *= 0.96
    return {k: QPointF(*v) for k, v in pos.items()}


def layered_layout(nodes, edges, hops):
    layers = {}
    for n in nodes:
        layers.setdefault(hops.get(n["key"], 0), []).append(n["key"])
    pos = {}
    order = {}
    for h in sorted(layers):
        keys = layers[h]
        if h > 0:
            # order by the average position of predecessors to reduce crossings
            def anchor(k):
                prev = [order[e["src"]] for e in edges if e["dst"] == k and e["src"] in order] + [
                    order[e["dst"]] for e in edges if e["src"] == k and e["dst"] in order
                ]
                return sum(prev) / len(prev) if prev else 0

            keys.sort(key=anchor)
        gap = 86 if len(keys) < 12 else 60
        for i, k in enumerate(keys):
            y = (i - (len(keys) - 1) / 2) * gap
            pos[k] = QPointF(h * 200, y)
            order[k] = y
    return pos
