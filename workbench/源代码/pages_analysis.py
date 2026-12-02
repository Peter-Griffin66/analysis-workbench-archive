"""Analysis pages built on matched events."""

import html
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QDoubleSpinBox,
    QAbstractItemView,
)
from PySide6.QtGui import QColor

import analysis as A
import theme
from graph_view import NetworkView
from page_base import H, V, Page, splitter
from timeline_view import EventTimeline, LineChart, StationStrip
from widgets import (
    EVENT_WIDTHS,
    RECORD_WIDTHS,
    DataTable,
    EvidenceDialog,
    InfoPanel,
    button,
    event_columns,
    evidence_html,
    hbox,
    label,
    record_columns,
)


def combo(items, current=None):
    c = QComboBox()
    for text, data in items:
        c.addItem(text, data)
    if current is not None:
        c.setCurrentIndex(max(0, c.findData(current)))
    return c


def chip(text, callback):
    b = button(text + "  ✕", callback, "chip")
    return b


class EventsMixin:
    """Events table + evidence dialog shared by several pages."""

    def make_events_table(self, title="事件明细"):
        t = DataTable(event_columns(self.ws), title=title)
        t.set_warn(lambda e: bool(e["issues"]))
        t.activated.connect(self.open_event)
        t.menu_builder = self.event_menu
        return t

    def open_event(self, e):
        if e:
            EvidenceDialog(
                self.ws,
                self.ws.records_of(e),
                f"{self.ws.label(e['src'])} → {self.ws.label(e['dst'])} · {e['status']}",
                self,
                e["notes"],
            ).exec()

    def event_menu(self, menu, e):
        menu.addAction("查看原始记录", lambda: self.open_event(e))
        for key in (e["src"], e["dst"]):
            if key.startswith("p:"):
                menu.addAction(f"以 {key[2:]} 为分析对象", lambda k=key: self.app.set_person(k[2:]))
        if e["kind"] == "funds":
            menu.addAction("从接收方继续追踪资金", lambda: self.app.go("trace", start=e["dst"]))
            menu.addAction(
                "追溯发起方的资金来源", lambda: self.app.go("trace", start=e["src"], direction="up")
            )


# ====================================================================== relations


class RelationsPage(Page, EventsMixin):
    key = "relations"
    title = "关系图谱"
    subtitle = ""

    def __init__(self, app):
        super().__init__(app)
        self.local_range = None
        self.focus_edge = None
        self.depth = combo([("直接往来（1 层）", 1), ("扩展两层", 2)], 1)
        self.top = combo([("每个对象前 5 个", 5), ("前 10 个", 10), ("前 20 个", 20), ("前 50 个", 50)], 10)
        self.min_amount = combo(
            [("金额不限", 0), ("≥ 1 千", 1000), ("≥ 1 万", 10000), ("≥ 10 万", 100000)], 0
        )
        self.pseudo = QCheckBox("显示现金/费用节点")
        self.pseudo.setChecked(True)
        self.layout_box = combo(
            [("自动布局", "auto"), ("放射布局", "radial"), ("力导向布局", "force")], "auto"
        )
        for w in (self.depth, self.top, self.min_amount, self.layout_box):
            w.currentIndexChanged.connect(self.redraw)
        self.pseudo.toggled.connect(self.redraw)
        bar = hbox(
            label("范围", "muted"),
            self.depth,
            self.top,
            self.min_amount,
            self.pseudo,
            label("布局", "muted"),
            self.layout_box,
            None,
        )
        self.range_chip = chip("", self.clear_range)
        self.range_chip.hide()
        self.edge_chip = chip("", self.clear_edge)
        self.edge_chip.hide()
        bar.addWidget(self.range_chip)
        bar.addWidget(self.edge_chip)
        bar.addWidget(button("适应窗口", lambda: self.graph.fit()))
        bar.addWidget(button("导出图片", self.export_png))
        self.root.addLayout(bar)
        self.graph = NetworkView(self.ws)
        self.graph.nodeClicked.connect(self.node_clicked)
        self.graph.nodeActivated.connect(self.node_activated)
        self.graph.nodeMenu.connect(self.node_menu)
        self.graph.edgeClicked.connect(self.edge_clicked)
        self.timeline = EventTimeline(self.ws)
        self.timeline.picked.connect(self.pick_event)
        self.timeline.rangePicked.connect(self.set_range)
        self.main_table = self.make_events_table()
        self.main_table.selected.connect(self.event_selected)
        lower = QWidget()
        ll = QVBoxLayout(lower)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.timeline)
        ll.addWidget(self.main_table, 1)
        center = splitter(V, self.graph, lower, sizes=[470, 330], stretch=[3, 2])
        self.detail = InfoPanel()
        self.detail.anchorClicked.connect(self.follow)
        self.root.addWidget(splitter(H, center, self.detail, sizes=[1100, 330], stretch=[4, 1]), 1)
        legend = (
            f"<span style='color:{theme.CALLS}'>━ 通信</span>　<span style='color:{theme.FUNDS}'>━ 资金</span>　线越粗＝次数/金额越大　"
            f"<span style='color:{theme.WARN}'>⚠ 需核对</span>　虚线＝身份候选匹配　灰色方框＝无对手账号的现金/费用　"
            "单击节点或连线查看明细，双击节点设为分析对象，右键更多操作，滚轮缩放"
        )
        self.root.addWidget(label(legend, "muted", True, rich=True))

    def refresh(self):
        s = self.scope()
        start, end = self.local_range or (s["start"], s["end"])
        self.net = A.network(
            self.ws,
            s["person"],
            tuple(s["kinds"]),
            start,
            end,
            depth=self.depth.currentData(),
            top_n=self.top.currentData(),
            min_amount=self.min_amount.currentData(),
            show_pseudo=self.pseudo.isChecked(),
        )
        self.graph.set_network(self.net, self.layout_box.currentData())
        ids = {i for e in self.net["edges"] for i in e["ids"]}
        if self.focus_edge:
            ids &= set(self.focus_edge["ids"])
        self.events = [self.ws.event_by_id[i] for i in sorted(ids)]
        self.events.sort(key=lambda e: e["time"])
        self.main_table.set_rows(self.events, widths=EVENT_WIDTHS)
        lanes = "kind" if not s["person"] else "kind"
        self.timeline.set_events(self.events, lanes, start, end)
        people = sum(n["kind"] == "person" for n in self.net["nodes"])
        self.set_subtitle(
            f"{self.scope_text()}  ·  {len(self.net['nodes'])} 个节点（{people} 名已导入人物）· {len(self.net['edges'])} 条关系 · {len(self.events):,} 个事件"
        )
        if self.focus_edge:
            self.graph.highlight(event_ids=self.focus_edge["ids"])
        center = self.net.get("center")
        if center:
            self.show_node(center)
        elif not self.focus_edge:
            self.detail.show_html(self.overview_html())

    def redraw(self, *_):
        self.focus_edge = None
        self.edge_chip.hide()
        self.dirty = True
        self.refresh_if_needed()

    def overview_html(self):
        return (
            "<h3 style='margin:0'>全部人物</h3><p>图中显示所有已导入人物之间的往来，以及每人往来最多的对手。"
            "选择左上角“分析对象”或双击某人，可查看其完整关系。</p>"
            f"<p style='color:{theme.INK_2}'>为保持可读，每个对象只画前 N 个对手，其余合并为“其余 N 个”虚线节点，明细表仍包含全部事件。</p>"
        )

    def show_node(self, key):
        esc = html.escape
        ws = self.ws
        if key.startswith("p:"):
            p = A.person_profile(ws, key[2:])
            body = [
                f"<h3 style='margin:0'>{esc(p['label'])}</h3><p style='color:{theme.INK_2};margin-top:2px'>已导入人物 · 文件标签，身份未核实</p>"
            ]
            if p["phones"]:
                body.append("号码：" + esc("、".join(p["phones"])) + "<br>")
            if p["cards"]:
                body.append("卡号：" + esc("、".join(p["cards"])) + "<br>")
            if p["alias_note"]:
                body.append(f"<span style='color:{theme.WARN}'>{esc(p['alias_note'])}</span><br>")
            if p["devices"]:
                body.append(f"设备 IMEI：{len(p['devices'])} 部<br>")
            body.append(
                f"<p>通话 {p['calls']:,} 条 · 交易 {p['funds']:,} 条<br>转入 {A.money(p['total_in'])} 元 · 转出 {A.money(p['total_out'])} 元<br>{esc(p['first'][:10])} 至 {esc(p['last'][:10])}</p>"
            )
            body.append(
                f"<p><a href='person:{esc(p['label'])}'>设为分析对象</a> · <a href='trace:{esc(key)}'>追踪资金去向</a> · <a href='traceup:{esc(key)}'>追溯资金来源</a> · <a href='page:timeline'>时间线</a> · <a href='page:charts'>统计图表</a></p>"
            )
        else:
            body = [f"<h3 style='margin:0'>{esc(ws.entities.full_label(key))}</h3>"]
            body.append(
                f"<p style='color:{theme.INK_2}'>{'未导入文件的对手' if key.startswith('x:') else '源表中没有对手账号的记录汇总' if key.startswith('c:') else '折叠的长尾对手'}</p>"
            )
            if key.startswith(("x:", "c:")) and any(
                e["dst"] == key or e["src"] == key for e in ws.events if e["kind"] == "funds"
            ):
                body.append(
                    f"<p><a href='trace:{esc(key)}'>从这里追踪资金</a> · <a href='traceup:{esc(key)}'>追溯来源</a></p>"
                )
        rel = [e for e in self.events if key in (e["src"], e["dst"])]
        if rel:
            body.append(f"<hr><b>图中相关事件 {len(rel):,} 个</b>（最近 5 个）<br>")
            for e in rel[-5:]:
                v = (
                    f"{e['duration']}秒"
                    if e["kind"] == "calls"
                    else A.money(Decimal(e["amount"] or 0)) + "元"
                )
                body.append(
                    f"{esc(e['time'])} {esc(ws.label(e['src']))}→{esc(ws.label(e['dst']))} {esc(v)}"
                    + (" ⚠" if e["issues"] else "")
                    + "<br>"
                )
        self.detail.show_html("".join(body))

    def node_clicked(self, key):
        self.graph.highlight([key])
        self.show_node(key)

    def node_activated(self, key):
        if key.startswith("p:"):
            self.app.set_person(key[2:])

    def node_menu(self, key, pos):
        m = QMenu(self)
        if key.startswith("p:"):
            m.addAction("设为分析对象", lambda: self.app.set_person(key[2:]))
            m.addAction("时间线", lambda: self.app.open_person(key[2:], "timeline"))
            m.addAction("统计图表", lambda: self.app.open_person(key[2:], "charts"))
        m.addAction("追踪资金去向", lambda: self.app.go("trace", start=key))
        m.addAction("追溯资金来源", lambda: self.app.go("trace", start=key, direction="up"))
        m.addAction("只看与它相关的事件", lambda: self.filter_node(key))
        if key.startswith("x:"):
            m.addAction(
                "复制号码/卡号",
                lambda: __import__("PySide6.QtWidgets", fromlist=["QApplication"])
                .QApplication.clipboard()
                .setText(key[2:]),
            )
        m.exec(pos)

    def filter_node(self, key):
        ids = [e["id"] for e in self.events if key in (e["src"], e["dst"])]
        self.edge_clicked(dict(ids=ids, src=key, dst=key, kind="calls", label=self.ws.label(key)))

    def edge_clicked(self, edge):
        self.focus_edge = edge
        name = edge.get("label") or f"{self.ws.label(edge['src'])} → {self.ws.label(edge['dst'])}"
        self.edge_chip.setText(f"只看：{name}  ✕")
        self.edge_chip.show()
        wanted = set(edge["ids"])
        rows = [e for e in self.events if e["id"] in wanted]
        self.main_table.set_rows(rows, widths=EVENT_WIDTHS)
        self.graph.highlight(event_ids=wanted)
        if rows:
            self.detail.show_html(
                evidence_html(
                    self.ws, self.ws.records_of(rows[0]), f"{name} · {len(rows)} 个事件（首个事件来源）"
                )
            )

    def clear_edge(self):
        self.focus_edge = None
        self.edge_chip.hide()
        self.main_table.set_rows(self.events, widths=EVENT_WIDTHS)
        self.graph.highlight()

    def event_selected(self, e):
        if not e:
            return
        self.timeline.selected = {e["id"]}
        self.timeline.update()
        self.graph.highlight([e["src"], e["dst"]], [e["id"]])
        notes = "".join(f"<p>ℹ {html.escape(n)}</p>" for n in e["notes"])
        self.detail.show_html(
            f"<p><b>{html.escape(e['status'])}</b></p>{notes}"
            + evidence_html(
                self.ws, self.ws.records_of(e), f"{self.ws.label(e['src'])} → {self.ws.label(e['dst'])}"
            )
        )

    def pick_event(self, eid):
        for i, row in enumerate(self.main_table.rows()):
            if row["id"] == eid:
                self.main_table.view.selectRow(i)
                break

    def set_range(self, a, b):
        self.local_range = (a, b)
        self.range_chip.setText(f"时间段 {a[5:16]} – {b[5:16]}  ✕")
        self.range_chip.show()
        self.redraw()

    def clear_range(self):
        self.local_range = None
        self.range_chip.hide()
        self.redraw()

    def follow(self, url):
        s = url.toString()
        kind, _, value = s.partition(":")
        if kind == "person":
            self.app.set_person(value)
        elif kind == "trace":
            self.app.go("trace", start=value)
        elif kind == "traceup":
            self.app.go("trace", start=value, direction="up")
        elif kind == "page":
            self.app.go(value)

    def export_png(self):
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getSaveFileName(
            self, "导出关系图", str(self.app.export_dir() / "关系图.png"), "PNG (*.png)"
        )
        if path:
            self.graph.grab().save(path)
            self.app.status(f"已导出 {path}")

    def snapshot(self):
        return dict(
            depth=self.depth.currentData(),
            top=self.top.currentData(),
            min_amount=self.min_amount.currentData(),
            pseudo=self.pseudo.isChecked(),
            layout=self.layout_box.currentData(),
            local_range=self.local_range,
        )

    def restore(self, st):
        for box, key in (
            (self.depth, "depth"),
            (self.top, "top"),
            (self.min_amount, "min_amount"),
            (self.layout_box, "layout"),
        ):
            if key in st:
                box.setCurrentIndex(max(0, box.findData(st[key])))
        self.pseudo.setChecked(st.get("pseudo", True))
        if st.get("local_range"):
            self.set_range(*st["local_range"])


# ====================================================================== trace


class TracePage(Page, EventsMixin):
    key = "trace"
    title = "资金追踪"
    subtitle = "从一个账户出发，按时间先后逐跳追踪资金去向或来源（只使用有方向、达到金额门槛的交易）"

    def __init__(self, app):
        super().__init__(app)
        self.start = QComboBox()
        self.start.setEditable(True)
        self.start.setMinimumWidth(220)
        self.start.setToolTip("可选择人物、现金节点，或直接输入对手卡号")
        self.direction = combo([("向下游：钱去了哪里", "down"), ("向上游：钱从哪里来", "up")])
        self.hops = QSpinBox()
        self.hops.setRange(1, 10)
        self.hops.setValue(6)
        self.hops.setSuffix(" 跳")
        self.window = combo(
            [("每跳 6 小时内", 6), ("24 小时内", 24), ("72 小时内", 72), ("7 天内", 168), ("30 天内", 720)],
            24,
        )
        self.min_amount = combo(
            [("≥ 1 千", 1000), ("≥ 1 万", 10000), ("≥ 10 万", 100000), ("≥ 50 万", 500000)], 100000
        )
        self.tolerance = combo(
            [("金额不约束", None), ("不超过上一跳 +10%", 0.1), ("不超过上一跳 +30%", 0.3)], None
        )
        run = button("开始追踪", self.run, "primary")
        self.root.addLayout(
            hbox(
                label("起点", "muted"),
                self.start,
                self.direction,
                self.hops,
                self.window,
                self.min_amount,
                self.tolerance,
                run,
                None,
            )
        )
        self.graph = NetworkView(self.ws)
        self.graph.empty_text = "选择起点后点击“开始追踪”。日期范围取自顶部筛选。"
        self.graph.set_network(dict(nodes=[], edges=[]))
        self.graph.nodeActivated.connect(lambda k: self.set_start(k) or self.run())
        self.graph.nodeMenu.connect(self.node_menu)
        self.graph.edgeClicked.connect(lambda e: self.show_events(e["ids"]))
        self.paths = DataTable(title="资金路径")
        self.paths.selected.connect(self.path_selected)
        self.main_table = self.make_events_table("路径上的交易")
        right = splitter(V, self.paths, self.main_table, sizes=[300, 300])
        self.root.addWidget(splitter(H, self.graph, right, sizes=[860, 600], stretch=[3, 2]), 1)
        self.root.addWidget(
            label(
                "每一跳必须晚于上一跳（向上游则早于），且在所选时间窗内；同一路径不重复经过同一账户。灰色方框为现金/费用等无对手账号的记录，作为路径终点。双击节点以它为新起点。",
                "muted",
                True,
            )
        )
        self.result = None

    def fill_starts(self):
        current = self.start.currentData()
        self.start.blockSignals(True)
        self.start.clear()
        for p in self.ws.people:
            self.start.addItem(p, "p:" + p)
        pseudo = sorted(
            {e["src"] for e in self.ws.events if e["src"].startswith("c:")}
            | {e["dst"] for e in self.ws.events if e["dst"].startswith("c:")}
        )
        for k in pseudo:
            _, cat, owner = k.split(":", 2)
            self.start.addItem(f"{cat} · {owner}", k)
        if current:
            self.set_start(current)
        self.start.blockSignals(False)

    def set_start(self, key):
        i = self.start.findData(key)
        if i < 0:
            self.start.addItem(self.ws.label(key), key)
            i = self.start.count() - 1
        self.start.setCurrentIndex(i)

    def start_key(self):
        data = self.start.currentData()
        text = self.start.currentText().strip()
        if data and self.start.itemText(self.start.currentIndex()) == text:
            return data
        if text in self.ws.people:
            return "p:" + text
        return self.ws.entities.resolve(text)[0] if text else ""

    def configure(self, start=None, direction=None, run=True):
        self.fill_starts()
        if start:
            self.set_start(start)
        if direction:
            self.direction.setCurrentIndex(max(0, self.direction.findData(direction)))
        if run:
            self.run()

    def refresh(self):
        if self.start.count() == 0:
            self.fill_starts()
            person = self.scope()["person"]
            if person:
                self.set_start("p:" + person)
        if self.result is not None:
            self.run()

    def run(self):
        key = self.start_key()
        if not key:
            return
        s = self.scope()
        self.app.busy(True)
        try:
            self.result = A.trace(
                self.ws,
                key,
                self.direction.currentData(),
                self.hops.value(),
                self.window.currentData(),
                self.min_amount.currentData(),
                self.tolerance.currentData(),
                s["start"],
                s["end"] + " 23:59:59",
            )
        finally:
            self.app.busy(False)
        r = self.result
        events = [self.ws.event_by_id[i] for i in r["events"]]
        edges = A.aggregate(events)
        nodes = {}
        for k, hop in r["hops"].items():
            nodes[k] = dict(
                key=k,
                label=self.ws.label(k),
                kind=__import__("entities").node_kind(k),
                level=hop,
                calls=0,
                amount=Decimal(0),
                ids=[],
            )
        for e in edges.values():
            for k in (e["src"], e["dst"]):
                nodes[k]["amount"] += e["amount"]
        self.graph.empty_text = "没有找到满足条件的资金流。可放宽时间窗、降低金额门槛或扩大日期范围。"
        self.graph.set_network(
            dict(nodes=list(nodes.values()), edges=list(edges.values())),
            "layered",
            r["hops"] if self.direction.currentData() == "down" else {k: -v for k, v in r["hops"].items()},
        )
        self.graph.highlight([key])
        cols = [
            ("跳数", lambda p: p["hops"], lambda p: p["hops"], True),
            ("路径", lambda p: p["chain"]),
            ("开始", lambda p: p["first"]),
            ("结束", lambda p: p["last"]),
            (
                "首笔金额",
                lambda p: A.money(Decimal(p["start_amount"])),
                lambda p: Decimal(p["start_amount"]),
                True,
            ),
            (
                "末笔金额",
                lambda p: A.money(Decimal(p["end_amount"])),
                lambda p: Decimal(p["end_amount"]),
                True,
            ),
            ("核对", lambda p: f"⚠ {p['issues']}" if p["issues"] else "—"),
        ]
        self.paths.set_rows(r["paths"], cols, widths=[44, 420, 140, 140, 90, 90, 50])
        self.paths.set_warn(lambda p: bool(p["issues"]))
        self.main_table.set_rows(sorted(events, key=lambda e: e["time"]), widths=EVENT_WIDTHS)
        word = "去向" if self.direction.currentData() == "down" else "来源"
        self.set_subtitle(
            f"从 {self.ws.label(key)} 追踪资金{word} · {self.scope_text(False)} · {len(r['paths'])} 条路径 · {len(events)} 笔交易"
            + (" · 结果过多已截断，请提高金额门槛" if r["truncated"] else "")
        )
        self.paths.select_first()

    def path_selected(self, p):
        if p:
            self.show_events(p["path"])

    def show_events(self, ids):
        events = [self.ws.event_by_id[i] for i in ids]
        self.main_table.set_rows(events, widths=EVENT_WIDTHS)
        self.graph.highlight({k for e in events for k in (e["src"], e["dst"])}, ids)

    def node_menu(self, key, pos):
        m = QMenu(self)
        m.addAction(
            "以此为新起点追踪去向",
            lambda: (self.set_start(key), self.direction.setCurrentIndex(0), self.run()),
        )
        m.addAction(
            "以此为新起点追溯来源",
            lambda: (self.set_start(key), self.direction.setCurrentIndex(1), self.run()),
        )
        if key.startswith("p:"):
            m.addAction("在关系图谱中查看", lambda: self.app.open_person(key[2:], "relations"))
        m.exec(pos)

    def snapshot(self):
        return dict(
            start=self.start_key(),
            direction=self.direction.currentData(),
            hops=self.hops.value(),
            window=self.window.currentData(),
            min_amount=self.min_amount.currentData(),
            ran=self.result is not None,
        )

    def restore(self, st):
        self.fill_starts()
        if st.get("start"):
            self.set_start(st["start"])
        self.direction.setCurrentIndex(max(0, self.direction.findData(st.get("direction", "down"))))
        self.hops.setValue(st.get("hops", 6))
        self.window.setCurrentIndex(max(0, self.window.findData(st.get("window", 24))))
        self.min_amount.setCurrentIndex(max(0, self.min_amount.findData(st.get("min_amount", 100000))))
        if st.get("ran"):
            self.run()


# ====================================================================== timeline


class TimelinePage(Page, EventsMixin):
    key = "timeline"
    title = "通联与资金时间线"
    subtitle = "多人的通话与交易放在同一时间轴上；拖动选择时间段，单击标记查看来源"

    def __init__(self, app):
        super().__init__(app)
        self.local_range = None
        self.people = QListWidget()
        self.people.setMaximumWidth(190)
        self.people.itemChanged.connect(lambda *_: self.redraw())
        self.link = QCheckBox("标出“通话后交易”")
        self.link.setToolTip("交易发生前 60 分钟内，付款方或收款方有通话")
        self.link.toggled.connect(self.redraw)
        self.range_chip = chip("", self.clear_range)
        self.range_chip.hide()
        self.root.addLayout(
            hbox(
                self.link,
                None,
                self.range_chip,
                button("全选人物", lambda: self.check_all(True)),
                button("清空", lambda: self.check_all(False)),
            )
        )
        self.timeline = EventTimeline(self.ws)
        self.timeline.picked.connect(self.pick)
        self.timeline.rangePicked.connect(self.set_range)
        self.main_table = self.make_events_table()
        self.main_table.selected.connect(
            lambda e: e and (setattr(self.timeline, "selected", {e["id"]}), self.timeline.update())
        )
        right = splitter(V, self.timeline, self.main_table, sizes=[320, 360])
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(label("显示的人物", "h2"))
        ll.addWidget(self.people, 1)
        self.root.addWidget(splitter(H, left, right, sizes=[190, 1200], stretch=[0, 1]), 1)
        self.filled = False

    def check_all(self, on):
        self.people.blockSignals(True)
        for i in range(self.people.count()):
            self.people.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.people.blockSignals(False)
        self.redraw()

    def fill(self):
        person = self.scope()["person"]
        self.people.blockSignals(True)
        self.people.clear()
        for p in self.ws.people:
            it = QListWidgetItem(p)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(
                Qt.Checked if (p == person or (not person and self.people.count() < 4)) else Qt.Unchecked
            )
            self.people.addItem(it)
        self.people.blockSignals(False)
        self.filled_for = person

    def selected_people(self):
        return [
            self.people.item(i).text()
            for i in range(self.people.count())
            if self.people.item(i).checkState() == Qt.Checked
        ]

    def refresh(self):
        if not self.filled or self.filled_for != self.scope()["person"]:
            self.fill()
            self.filled = True
        s = self.scope()
        start, end = self.local_range or (s["start"], s["end"])
        people = self.selected_people()
        keys = {"p:" + p for p in people}
        events = [
            e
            for e in self.ws.query_events(None, tuple(s["kinds"]), start, end)
            if e["src"] in keys or e["dst"] in keys
        ]
        marked = set()
        if self.link.isChecked():
            for f in A.call_then_transfer(self.ws):
                if f["events"][0] in {e["id"] for e in events}:
                    marked.update(f["events"])
            events_marked = [e for e in events if e["id"] in marked]
            self.main_table.title.setText(f"通话后交易相关事件")
            table_rows = events_marked
        else:
            self.main_table.title.setText("事件明细")
            table_rows = events
        self.timeline.set_events(events, people, start, end, selected=marked)
        self.main_table.set_rows(table_rows, widths=EVENT_WIDTHS)
        self.set_subtitle(
            f"{len(people)} 人 · {start[:16]} 至 {end[:16]} · {len(events):,} 个事件"
            + (f" · 标出 {len(marked)} 个通话后交易相关事件" if marked else "")
        )

    def redraw(self, *_):
        self.dirty = True
        self.refresh_if_needed()

    def pick(self, eid):
        for i, row in enumerate(self.main_table.rows()):
            if row["id"] == eid:
                self.main_table.view.selectRow(i)
                return
        self.open_event(self.ws.event_by_id[eid])

    def set_range(self, a, b):
        self.local_range = (a, b)
        self.range_chip.setText(f"时间段 {a[:16]} – {b[:16]}  ✕")
        self.range_chip.show()
        self.redraw()

    def clear_range(self):
        self.local_range = None
        self.range_chip.hide()
        self.redraw()

    def snapshot(self):
        return dict(people=self.selected_people(), link=self.link.isChecked(), local_range=self.local_range)

    def restore(self, st):
        self.fill()
        self.filled = True
        wanted = set(st.get("people", []))
        self.people.blockSignals(True)
        for i in range(self.people.count()):
            it = self.people.item(i)
            it.setCheckState(Qt.Checked if it.text() in wanted else Qt.Unchecked)
        self.people.blockSignals(False)
        self.link.setChecked(st.get("link", False))
        if st.get("local_range"):
            self.set_range(*st["local_range"])


# ====================================================================== patterns


PARAMS = {
    "fast": [
        ("hours", "时间窗（小时）", 24, 1, 720),
        ("ratio", "转出比例 ≥", 0.8, 0.1, 1.0),
        ("min_amount", "转入金额 ≥", 50000, 0, 10**9),
    ],
    "fan": [
        ("days", "时间窗（天）", 7, 1, 90),
        ("min_sources", "来源个数 ≥", 5, 2, 100),
        ("max_targets", "转出对象 ≤", 2, 1, 20),
        ("ratio", "转出比例 ≥", 0.7, 0.1, 1.0),
    ],
    "cycle": [("max_len", "最多节点数", 4, 2, 6), ("min_amount", "每段累计金额 ≥", 0, 0, 10**9)],
    "call": [("minutes", "交易前分钟数", 60, 1, 1440), ("min_amount", "交易金额 ≥", 10000, 0, 10**9)],
    "round": [("unit", "整数单位", 10000, 100, 10**7), ("min_amount", "金额 ≥", 50000, 0, 10**9)],
    "night": [("start_hour", "开始（时）", 0, 0, 23), ("end_hour", "结束（时）", 6, 1, 24)],
}


class PatternsPage(Page):
    key = "patterns"
    title = "模式检测"
    subtitle = "一键检查常见可疑模式；每条发现都可回看来源记录"

    def __init__(self, app):
        super().__init__(app)
        self.cache = {}
        self.list = QListWidget()
        self.list.setMaximumWidth(260)
        self.list.currentRowChanged.connect(self.select_pattern)
        self.form_box = QGroupBox("参数")
        self.form = QFormLayout(self.form_box)
        self.inputs = {}
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.list, 1)
        ll.addWidget(self.form_box)
        ll.addWidget(button("按参数重新检测", self.rerun, "primary"))
        self.main_table = DataTable(title="发现")
        self.main_table.selected.connect(self.finding_selected)
        self.main_table.activated.connect(self.open_finding)
        self.main_table.menu_builder = self.finding_menu
        self.evidence = DataTable(record_columns(), title="依据（来源记录）")
        self.evidence.set_warn(lambda r: bool(r["issues"]))
        self.evidence.activated.connect(lambda r: EvidenceDialog(self.ws, [r], "原始字段", self).exec())
        right = splitter(V, self.main_table, self.evidence, sizes=[380, 280])
        self.root.addWidget(splitter(H, left, right, sizes=[260, 1200], stretch=[0, 1]), 1)
        self.root.addWidget(
            label("模式检测只提示需要核查的线索，不构成结论。结果随顶部“分析对象”和日期范围筛选。", "muted")
        )
        for key, name, desc, fn in A.PATTERNS:
            it = QListWidgetItem(name)
            it.setToolTip(desc)
            it.setData(Qt.UserRole, key)
            self.list.addItem(it)
        self.current = None

    def params(self, key):
        return (
            {k: (self.inputs[k].value()) for k, *_ in PARAMS[key]}
            if self.current == key and self.inputs
            else {k: d for k, _, d, *_ in PARAMS[key]}
        )

    def compute(self, key, params=None):
        params = params or {k: d for k, _, d, *_ in PARAMS[key]}
        ck = (key, tuple(sorted(params.items())), len(self.ws.events))
        if ck not in self.cache:
            fn = next(f for k, n, d, f in A.PATTERNS if k == key)
            self.cache[ck] = fn(self.ws, **params)
        return self.cache[ck]

    def scoped(self, findings):
        s = self.scope()
        end = s["end"] + " 23:59:59"
        return [
            f
            for f in findings
            if s["start"] <= f["time"] <= end
            and (not s["person"] or s["person"] in f["person"] or s["person"] in f["title"])
        ]

    def refresh(self):
        self.cache = {k: v for k, v in self.cache.items() if k[2] == len(self.ws.events)}
        for i, (key, name, desc, fn) in enumerate(A.PATTERNS):
            n = len(self.scoped(self.compute(key, self.params(key))))
            self.list.item(i).setText(f"{name}    {n:,}")
        if self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        else:
            self.show_findings()
        self.set_subtitle(f"{self.scope_text(False)} · 每条发现都可回看来源记录")

    def select_pattern(self, i):
        if i < 0:
            return
        key = self.list.item(i).data(Qt.UserRole)
        self.current = None
        while self.form.rowCount():
            self.form.removeRow(0)
        self.inputs = {}
        for k, title, default, lo, hi in PARAMS[key]:
            w = QDoubleSpinBox() if isinstance(default, float) else QSpinBox()
            w.setRange(lo, hi)
            if isinstance(default, float):
                w.setSingleStep(0.05)
            w.setValue(default)
            self.form.addRow(title, w)
            self.inputs[k] = w
        self.current = key
        self.show_findings()

    def rerun(self):
        self.show_findings()
        i = self.list.currentRow()
        key, name = A.PATTERNS[i][0], A.PATTERNS[i][1]
        self.list.item(i).setText(f"{name}    {len(self.scoped(self.compute(key, self.params(key)))):,}")

    def show_findings(self):
        if not self.current:
            return
        self.app.busy(True)
        try:
            found = self.scoped(self.compute(self.current, self.params(self.current)))
        finally:
            self.app.busy(False)
        cols = [
            ("时间", lambda f: f["time"]),
            ("人物", lambda f: f["person"]),
            ("发现", lambda f: f["title"]),
            ("说明", lambda f: f["detail"]),
            (
                "金额",
                lambda f: A.money(Decimal(f["amount"])) if f["amount"] else "—",
                lambda f: Decimal(f["amount"] or 0),
                True,
            ),
            ("依据", lambda f: f"{len(f['records'])} 条", lambda f: len(f["records"]), True),
        ]
        self.main_table.title.setText(next(n for k, n, d, f in A.PATTERNS if k == self.current))
        self.main_table.set_rows(found, cols, widths=[150, 120, 380, 360, 90, 60])
        self.main_table.select_first()
        if not found:
            self.evidence.set_rows([], widths=RECORD_WIDTHS)

    def finding_selected(self, f):
        if f:
            self.evidence.set_rows(
                [self.ws.by_id[i] for i in f["records"] if i in self.ws.by_id], widths=RECORD_WIDTHS
            )

    def open_finding(self, f):
        if f:
            EvidenceDialog(
                self.ws,
                [self.ws.by_id[i] for i in f["records"][:12] if i in self.ws.by_id],
                f["title"],
                self,
                [f["detail"]],
            ).exec()

    def finding_menu(self, menu, f):
        menu.addAction("查看全部依据", lambda: self.open_finding(f))
        people = [p for p in self.ws.people if p in f["person"]]
        for p in people[:3]:
            menu.addAction(f"在关系图谱中查看 {p}", lambda p=p: self.app.open_person(p, "relations"))
        if f["events"]:
            e = self.ws.event_by_id.get(f["events"][0])
            if e and e["kind"] == "funds":
                menu.addAction("从这笔交易继续追踪", lambda: self.app.go("trace", start=e["dst"]))


# ====================================================================== common contacts


class ContactsPage(Page, EventsMixin):
    key = "contacts"
    title = "共同联系人"
    subtitle = "选择两人或多人，找出他们共同的通话对象与交易对手"

    def __init__(self, app):
        super().__init__(app)
        self.people = QListWidget()
        self.people.setMaximumWidth(190)
        self.people.itemChanged.connect(lambda *_: self.redraw())
        self.matrix = QTableWidget()
        self.matrix.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.matrix.setMaximumHeight(230)
        self.main_table = DataTable(title="共同联系对象")
        self.main_table.selected.connect(self.contact_selected)
        self.events = self.make_events_table("与所选对象的往来")
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(label("参与比较的人物", "h2"))
        ll.addWidget(self.people, 1)
        mid = QWidget()
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(label("两两共同联系对象数（颜色越深越多）", "h2"))
        ml.addWidget(self.matrix)
        ml.addWidget(splitter(V, self.main_table, self.events, sizes=[300, 220]), 1)
        self.root.addWidget(splitter(H, left, mid, sizes=[190, 1200], stretch=[0, 1]), 1)
        self.filled = False

    def fill(self):
        self.people.blockSignals(True)
        self.people.clear()
        person = self.scope()["person"]
        for p in self.ws.people:
            it = QListWidgetItem(p)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            self.people.addItem(it)
        self.people.blockSignals(False)
        self.filled = True

    def selected_people(self):
        return [
            self.people.item(i).text()
            for i in range(self.people.count())
            if self.people.item(i).checkState() == Qt.Checked
        ]

    def redraw(self):
        self.dirty = True
        self.refresh_if_needed()

    def refresh(self):
        if not self.filled:
            self.fill()
        s = self.scope()
        persons = self.selected_people()
        res = A.common_contacts(self.ws, persons, tuple(s["kinds"]), s["start"], s["end"])
        self.result = res
        self.matrix.clear()
        self.matrix.setRowCount(len(persons))
        self.matrix.setColumnCount(len(persons))
        self.matrix.setHorizontalHeaderLabels(persons)
        self.matrix.setVerticalHeaderLabels(persons)
        mx = max([v for (a, b), v in res["matrix"].items() if a != b] or [1]) or 1
        for i, a in enumerate(persons):
            for j, b in enumerate(persons):
                v = res["matrix"][(a, b)]
                it = QTableWidgetItem("—" if a == b else str(v))
                it.setTextAlignment(Qt.AlignCenter)
                if a != b:
                    t = v / mx
                    it.setBackground(QColor(theme.ramp(t)))
                    it.setForeground(QColor("white" if t > 0.55 else theme.INK))
                    it.setToolTip(theme.tip(f"{a} 与 {b} 共同联系对象 {v} 个"))
                self.matrix.setItem(i, j, it)
        self.matrix.resizeColumnsToContents()
        cols = [
            ("联系对象", lambda r: r["label"]),
            ("涉及人数", lambda r: r["persons"], lambda r: r["persons"], True),
        ]
        for p in persons:
            cols.append(
                (
                    p,
                    (lambda p: lambda r: fmt_contact(r["per"][p]))(p),
                    (lambda p: lambda r: (r["per"][p] or {}).get("count", 0))(p),
                    True,
                )
            )
        self.main_table.set_rows(res["rows"], cols, widths=[230, 70] + [120] * len(persons))
        self.main_table.select_first()
        self.set_subtitle(
            f"{len(persons)} 人 · {self.scope_text()} · {len(res['rows'])} 个对象与两人或以上有往来"
        )

    def contact_selected(self, r):
        if r:
            self.events.set_rows(
                sorted((self.ws.event_by_id[i] for i in r["ids"]), key=lambda e: e["time"]),
                widths=EVENT_WIDTHS,
            )

    def snapshot(self):
        return dict(people=self.selected_people())

    def restore(self, st):
        self.fill()
        wanted = set(st.get("people", self.ws.people))
        self.people.blockSignals(True)
        for i in range(self.people.count()):
            it = self.people.item(i)
            it.setCheckState(Qt.Checked if it.text() in wanted else Qt.Unchecked)
        self.people.blockSignals(False)


def fmt_contact(v):
    if not v:
        return "—"
    parts = [f"{v['count']} 次"]
    if v["amount"]:
        parts.append(A.money(v["amount"]) + "元")
    return " · ".join(parts)


# ====================================================================== location & devices


class LocationPage(Page):
    key = "location"
    title = "位置、设备与余额"
    subtitle = "基站轨迹、同基站伴随、设备（IMEI）关联和账户余额"

    def __init__(self, app):
        super().__init__(app)
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs, 1)
        # stations
        self.strip = StationStrip()
        self.strip.picked.connect(self.open_record)
        self.station_table = DataTable(title="基站使用次数", export=True)
        page = splitter(V, self.strip, self.station_table, sizes=[360, 240])
        self.tabs.addTab(page, "基站轨迹")
        # co-location
        w = QWidget()
        wl = QVBoxLayout(w)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 1440)
        self.minutes.setValue(30)
        self.minutes.setSuffix(" 分钟内")
        wl.addLayout(
            hbox(
                label("两部手机在同一基站（LAC＋小区）出现，时间相差", "muted"),
                self.minutes,
                button("重新检测", self.run_coloc),
                None,
            )
        )
        self.coloc = DataTable(title="同基站伴随")
        self.coloc.activated.connect(
            lambda f: EvidenceDialog(
                self.ws, [self.ws.by_id[i] for i in f["records"]], f["title"], self
            ).exec()
        )
        wl.addWidget(self.coloc, 1)
        wl.addWidget(
            label(
                "基站信息只说明手机由同一小区服务，覆盖范围可达数百米到数公里；需结合其他证据判断。",
                "muted",
                True,
            )
        )
        self.tabs.addTab(w, "同基站伴随")
        # devices
        d = QWidget()
        dl = QVBoxLayout(d)
        self.devices = DataTable(title="设备（IMEI）与使用人物")
        self.devices.set_warn(lambda r: r["shared"])
        dl.addWidget(self.devices, 1)
        dl.addWidget(
            label(
                "同一 IMEI 出现在多人话单中，可能是同一部手机换卡使用；需结合号码归属与时间核实。",
                "muted",
                True,
            )
        )
        self.tabs.addTab(d, "设备关联")
        # balance
        self.balance = LineChart("账户余额")
        self.balance.picked.connect(self.open_record)
        self.balance_table = DataTable(
            record_columns()
            + [("余额", lambda r: r.get("balance") or "—", lambda r: float(r.get("balance") or 0), True)],
            title="带余额的交易",
        )
        self.tabs.addTab(splitter(V, self.balance, self.balance_table, sizes=[320, 280]), "账户余额")
        self.tabs.currentChanged.connect(lambda *_: self.on_scope_changed())

    def open_record(self, rid):
        r = self.ws.by_id.get(rid)
        if r:
            EvidenceDialog(self.ws, [r], "原始字段", self).exec()

    def refresh(self):
        s = self.scope()
        person = s["person"] or next((p for p in self.ws.people if self.ws.entities.persons[p].phones), "")
        tab = self.tabs.currentIndex()
        if tab == 0:
            track = A.station_track(self.ws, person, s["start"], s["end"])
            self.strip.set_track(track)
            self.station_table.set_rows(
                track["stations"],
                [("基站（LAC-小区）", lambda x: x[0]), ("出现次数", lambda x: x[1], lambda x: x[1], True)],
                widths=[200, 80],
            )
            self.set_subtitle(
                f"{person} 的基站轨迹 · {s['start']} 至 {s['end']} · 共 {len(track['points'])} 条带基站的通话"
                + ("" if s["person"] else "（未选择分析对象，显示第一位有话单的人物）")
            )
        elif tab == 1:
            self.run_coloc()
        elif tab == 2:
            rows = []
            for p in self.ws.entities.persons.values():
                for imei, n in p.devices.items():
                    rows.append((imei, p.label, n))
            by = {}
            for imei, person_label, n in rows:
                by.setdefault(imei, {})[person_label] = n
            table = [dict(imei=i, owners=o, shared=len(o) > 1) for i, o in by.items()]
            table.sort(key=lambda r: (-len(r["owners"]), r["imei"]))
            self.devices.set_rows(
                table,
                [
                    ("IMEI", lambda r: r["imei"]),
                    ("使用人物", lambda r: "、".join(f"{k}（{v} 条）" for k, v in r["owners"].items())),
                    ("人数", lambda r: len(r["owners"]), lambda r: len(r["owners"]), True),
                    ("提示", lambda r: "⚠ 多人共用" if r["shared"] else "—"),
                ],
                widths=[180, 420, 60, 120],
            )
            self.set_subtitle(f"{len(table)} 个设备 · {sum(r['shared'] for r in table)} 个出现在多人话单中")
        else:
            person = s["person"] or next((p for p in self.ws.people if A.balance_series(self.ws, p)), "")
            pts = A.balance_series(self.ws, person)
            pts = [x for x in pts if s["start"] <= x[0][:10] <= s["end"]]
            self.balance.set_points(pts, f"{person} · 账户余额")
            self.balance_table.set_rows([self.ws.by_id[x[2]] for x in pts], widths=RECORD_WIDTHS + [90])
            self.set_subtitle(
                f"{person} 的账户余额 · {len(pts)} 条带余额的交易"
                + ("" if s["person"] else "（未选择分析对象，显示第一位有余额字段的人物）")
            )

    def run_coloc(self):
        s = self.scope()
        found = A.colocation(self.ws, self.minutes.value(), s["start"], s["end"] + " 23:59:59")
        if s["person"]:
            found = [f for f in found if s["person"] in f["person"]]
        self.coloc.set_rows(
            found,
            [
                ("时间", lambda f: f["time"]),
                ("人物", lambda f: f["person"]),
                ("发现", lambda f: f["title"]),
                ("说明", lambda f: f["detail"]),
            ],
            widths=[150, 150, 320, 420],
        )
        self.set_subtitle(f"{self.scope_text(False)} · {len(found)} 次同基站伴随")


# ====================================================================== charts


class ChartsPage(Page):
    key = "charts"
    title = "统计图表"
    subtitle = "趋势、排名、构成、时段、分布与净资金流向；点击图形联动来源明细"

    def __init__(self, app):
        super().__init__(app)
        from chart_ui import ChartPanel

        self.root.setContentsMargins(0, 8, 0, 0)
        self.title_label.hide()
        self.subtitle_label.hide()
        self.panel = ChartPanel(
            self.ws.records,
            embedded=True,
            on_raw=lambda r: EvidenceDialog(self.ws, [r], "原始字段", self).exec(),
        )
        self.root.addWidget(self.panel, 1)

    def on_data_changed(self):
        self.panel.records = self.ws.records
        super().on_data_changed()

    def refresh(self):
        s = self.scope()
        if len(s["kinds"]) == 1:
            self.panel.kind.setCurrentIndex(0 if s["kinds"][0] == "calls" else 1)
        self.panel.apply_scope(s["person"], s["start"], s["end"])

    def snapshot(self):
        p = self.panel
        return dict(
            analysis=p.analysis,
            kind=p.kind.currentData(),
            style=p.style.currentData(),
            metric=p.metric_box.currentData(),
            grain=p.grain.currentData(),
        )

    def restore(self, st):
        p = self.panel
        if st.get("analysis"):
            p.change_analysis(st["analysis"])
        for box, key in ((p.kind, "kind"), (p.style, "style"), (p.metric_box, "metric"), (p.grain, "grain")):
            if key in st:
                box.setCurrentIndex(max(0, box.findData(st[key])))
