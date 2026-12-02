"""Data pages: case overview, import (with column mapping) and cleaning/review."""

import html
from collections import Counter
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import analysis as A
import importer
import theme
from page_base import H, V, Page, splitter
from widgets import (
    RECORD_WIDTHS,
    Card,
    DataTable,
    EvidenceDialog,
    InfoPanel,
    button,
    hbox,
    label,
    record_columns,
)

ISSUE_HELP = {
    "长标识精度风险": "号码/卡号在源表中以数字格式保存且超过 15 位，Excel 已丢失末尾数字。保留读取值；需向数据提供方索取文本格式原件。",
    "对手或本人标识缺失": "该行没有对手账号或号码。现金存取、手续费等常见；在关系图中以灰色“现金存入 / 现金支取 / 费用利息 / 对手缺失”节点表示。",
    "方向无法识别": "源表方向列为空或不是“主叫/被叫/转入/转出”。不推测方向；可在导入模板中明确改用金额符号等规则。",
    "星期不一致": "原文中的“星期几”与日期不符。保留日期并提示核对原始导出。",
    "金额无法规范化": "金额格式不符合千分位/两位小数规则，标准金额留空，不参与金额统计。",
    "负金额待核": "金额带负号但方向列已给出方向，保留原始符号，未反转方向。",
    "时间无法解析": "时间格式无法识别，不进入时间轴和时间统计。",
    "币种缺失": "未提供币种，不自动补填 CNY；金额统计按币种分开。",
    "时长无法解析": "通话时长格式无法识别，时长留空，不按 0 秒处理。",
    "双边差异": "同一事件在双方文件中的时间、时长或币种不一致。两侧值全部保留。",
    "身份候选匹配": "卡号精度受损，只能按前若干位与某人的卡号候选匹配；需人工确认。",
}


# ====================================================================== overview


class OverviewPage(Page):
    key = "overview"
    title = "案件概览"
    subtitle = "数据来源、人物与需要优先关注的问题"

    def __init__(self, app):
        super().__init__(app)
        self.add_action(button("导入数据…", lambda: app.go("import"), "primary"))
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.cards = {
            k: Card(c)
            for k, c in [
                ("files", "源文件"),
                ("records", "来源记录"),
                ("people", "人物（文件标签）"),
                ("events", "去重后事件"),
                ("issues", "需核对记录"),
                ("span", "时间跨度"),
            ]
        }
        for c in self.cards.values():
            cards.addWidget(c, 1)
        self.root.addLayout(cards)
        self.main_table = DataTable(title="人物", export=True)
        self.main_table.activated.connect(lambda p: self.app.open_person(p["label"], "relations"))
        self.main_table.menu_builder = self.person_menu
        self.alerts = InfoPanel()
        self.alerts.anchorClicked.connect(self.follow)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.main_table, 1)
        ll.addWidget(
            label("双击人物打开关系图谱；右键查看更多分析。人物按源文件标签归组，身份未核实。", "muted")
        )
        self.root.addWidget(splitter(H, left, self.alerts, sizes=[900, 420], stretch=[3, 1]), 1)

    def person_menu(self, menu, p):
        for text, page in [
            ("关系图谱", "relations"),
            ("资金追踪（钱去了哪里）", "trace"),
            ("时间线", "timeline"),
            ("统计图表", "charts"),
            ("位置与设备", "location"),
        ]:
            menu.addAction(text, lambda pg=page: self.app.open_person(p["label"], pg))

    def refresh(self):
        s = self.ws.summary()
        self.cards["files"].set(f"{s['files']}", "Excel 源表，只读")
        self.cards["records"].set(f"{s['records']:,}", f"话单 {s['calls']:,} · 账单 {s['funds']:,}")
        self.cards["people"].set(f"{s['people']}", "按文件标签，未核实身份")
        self.cards["events"].set(f"{s['events']:,}", f"其中 {s['matched']} 组双边自动匹配")
        self.cards["issues"].set(f"{s['issue_records']:,}", "⚠ 保留原值，待人工核对")
        self.cards["span"].set(
            f"{s['span'][0][:7]} – {s['span'][1][:7]}", f"{s['span'][0]} 至 {s['span'][1]}"
        )
        profiles = [A.person_profile(self.ws, p) for p in self.ws.people]
        cols = [
            ("人物", lambda p: p["label"]),
            ("话单号码", lambda p: "、".join(p["phones"]) or "—"),
            ("银行卡号", lambda p: "、".join(p["cards"]) or "—"),
            ("通话", lambda p: p["calls"], lambda p: p["calls"], True),
            ("交易", lambda p: p["funds"], lambda p: p["funds"], True),
            (
                "转入合计",
                lambda p: A.money(p["total_in"]) if p["funds"] else "—",
                lambda p: p["total_in"],
                True,
            ),
            (
                "转出合计",
                lambda p: A.money(p["total_out"]) if p["funds"] else "—",
                lambda p: p["total_out"],
                True,
            ),
            (
                "设备",
                lambda p: f"{len(p['devices'])} 部" if p["devices"] else "—",
                lambda p: len(p["devices"]),
                True,
            ),
            ("起止时间", lambda p: f"{p['first'][:10]} 至 {p['last'][:10]}"),
            (
                "说明",
                lambda p: p["alias_note"] or ("⚠ " + str(p["issues"]) + " 条需核对" if p["issues"] else "—"),
            ),
        ]
        self.main_table.set_rows(profiles, cols, widths=[90, 120, 170, 60, 60, 90, 90, 50, 170, 200])
        self.alerts.show_html(self.alert_html(s))

    def alert_html(self, s):
        esc = html.escape
        shared, multi = self.ws.entities.shared_devices()
        parts = [f"<h3 style='margin:0 0 6px 0'>需要优先关注</h3>"]
        if shared:
            parts.append(
                f"<p><b style='color:{theme.WARN}'>⚠ 同一设备（IMEI）出现在多人话单中</b></p><ul style='margin-top:0'>"
            )
            for imei, owners in list(shared.items())[:6]:
                parts.append(
                    f"<li>{esc(imei)}：{esc('、'.join(f'{o}（{n} 条）' for o, n in owners.items()))}</li>"
                )
            parts.append("</ul><p><a href='go:location'>查看设备关联 →</a></p>")
        one_sided = [e for e in self.ws.events if e["status"].startswith("单边记录（")]
        parts.append(
            f"<p><b>双边匹配</b><br>{s['matched']} 组通话/交易在双方文件中都找到，已合并为一个事件（原始行全部保留）。"
            f"{s['status'].get('双边存在差异', 0)} 组两侧数值不一致；{len(one_sided)} 条发生在两名已导入人物之间，但对方文件中未见对应行。"
            f"<br><a href='go:cleaning'>查看差异与核对项 →</a></p>"
        )
        cash = [
            e
            for e in self.ws.events
            if e["src"].startswith("c:现金存入") and e["amount"] and Decimal(e["amount"]) >= 100000
        ]
        if cash:
            parts.append("<p><b>大额现金存入</b>（≥10 万，无对手账号）<br>")
            for e in sorted(cash, key=lambda e: -Decimal(e["amount"]))[:5]:
                parts.append(
                    f"{esc(e['time'])} {esc(self.ws.label(e['dst']))} {A.money(Decimal(e['amount']))} 元 · <a href='trace:{esc(e['src'])}'>追踪去向</a><br>"
                )
            parts.append("</p>")
        parts.append("<p><b>数据核对</b><br>")
        for issue, n in sorted(s["issues"].items(), key=lambda kv: -kv[1]):
            parts.append(f"<span title='{esc(ISSUE_HELP.get(issue, ''))}'>{esc(issue)} <b>{n}</b></span><br>")
        parts.append("<a href='go:cleaning'>打开数据清洗 →</a></p>")
        rules = [f for f in self.ws.files.values() if f["direction_rule"] == "amount_sign"]
        if rules:
            parts.append(
                f"<p><b>导入模板规则</b><br>{len(rules)} 个文件没有方向列，按已确认模板以金额符号推定方向（负数＝转出）：{esc('、'.join(f['name'] for f in rules))}</p>"
            )
        return "".join(parts)

    def follow(self, url):
        s = url.toString()
        if s.startswith("go:"):
            self.app.go(s[3:])
        elif s.startswith("trace:"):
            self.app.go("trace", start=s[6:])


# ====================================================================== import


class ImportDialog(QDialog):
    """Confirm record type, owner label, column mapping and direction rule for each new file."""

    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导入 Excel：确认列映射")
        self.resize(900, 640)
        self.templates = importer.load_templates()
        self.infos = [importer.inspect(p, self.templates) for p in paths]
        lay = QVBoxLayout(self)
        lay.addWidget(label("确认每个文件的类型、人物标签和列对应关系", "h1"))
        lay.addWidget(
            label("系统已按表头自动识别；带 * 的字段必须对应到一列。原始文件只读，不会被修改。", "muted")
        )
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.forms = []
        for info in self.infos:
            self.tabs.addTab(self.build_form(info), ("⚠ " if info["missing"] else "") + info["name"])
        self.save_template = QCheckBox("把本次列映射和规则保存为模板（表头相同的文件以后自动套用）")
        self.save_template.setChecked(True)
        lay.addWidget(self.save_template)
        self.feedback = label("", "notice", True)
        self.feedback.hide()
        lay.addWidget(self.feedback)
        lay.addLayout(
            hbox(None, button("取消", self.reject), button("开始导入", self.accept_if_valid, "primary"))
        )

    def build_form(self, info):
        page = QWidget()
        outer = QVBoxLayout(page)
        top = QFormLayout()
        owner = QLineEdit(info["owner"])
        kind = QComboBox()
        kind.addItem("话单（通信记录）", "calls")
        kind.addItem("账单（银行流水）", "funds")
        kind.setCurrentIndex(0 if info["kind"] == "calls" else 1)
        rule = QComboBox()
        rule.addItem("按“方向”列（主叫/被叫、转入/转出）", "column")
        rule.addItem("按金额符号：负数＝转出，正数＝转入", "amount_sign")
        rule.setCurrentIndex(1 if info["direction_rule"] == "amount_sign" else 0)
        top.addRow("人物标签", owner)
        top.addRow("记录类型", kind)
        top.addRow("方向规则", rule)
        outer.addLayout(top)
        note = label("", "notice", True)
        if info["template"]:
            note.setText(f"已套用模板：{info['template']}")
        elif info["suggested_rule"] == "amount_sign":
            note.setText(
                "该文件没有方向列，但金额有正负号。建议选择“按金额符号”。确认后每条记录都会标注此规则。"
            )
        note.setVisible(bool(note.text()))
        outer.addWidget(note)
        grid_box = QGroupBox("列对应关系")
        grid = QGridLayout(grid_box)
        outer.addWidget(grid_box, 1)
        form = dict(info=info, owner=owner, kind=kind, rule=rule, combos={}, grid=grid)

        def rebuild():
            while grid.count():
                w = grid.takeAt(0).widget()
                if w:
                    w.deleteLater()
            form["combos"] = {}
            k = kind.currentData()
            guess = importer.guess_mapping(k, info["headers"])
            guess.update(
                {f: h for f, h in info["mapping"].items() if f in importer.FIELDS[k]}
                if k == info["kind"]
                else {}
            )
            for i, field in enumerate(importer.FIELDS[k]):
                c = QComboBox()
                c.addItem("— 不使用 —", "")
                for h in info["headers"]:
                    if h:
                        c.addItem(h, h)
                c.setCurrentIndex(max(0, c.findData(guess.get(field, ""))))
                req = field in importer.REQUIRED[k]
                grid.addWidget(
                    label(FIELD_NAMES.get(field, field) + (" *" if req else "")), i // 2, (i % 2) * 2
                )
                grid.addWidget(c, i // 2, (i % 2) * 2 + 1)
                form["combos"][field] = c

        kind.currentIndexChanged.connect(rebuild)
        rebuild()
        self.forms.append(form)
        return page

    def results(self):
        out = []
        for f in self.forms:
            info = dict(f["info"])
            info["owner"] = f["owner"].text().strip() or info["owner"]
            info["kind"] = f["kind"].currentData()
            info["direction_rule"] = f["rule"].currentData()
            info["mapping"] = {k: c.currentData() for k, c in f["combos"].items() if c.currentData()}
            out.append(info)
        return out

    def accept_if_valid(self):
        problems = []
        for info in self.results():
            missing = [
                FIELD_NAMES.get(m, m) for m in importer.REQUIRED[info["kind"]] if m not in info["mapping"]
            ]
            if (
                info["kind"] == "funds"
                and "direction" not in info["mapping"]
                and info["direction_rule"] != "amount_sign"
            ):
                missing.append("方向（或选择按金额符号）")
            if missing:
                problems.append(f"{info['name']}：缺少 {'、'.join(missing)}")
        if problems:
            self.feedback.setText("请先补全列对应：\n" + "\n".join(problems))
            self.feedback.show()
            return
        if self.save_template.isChecked():
            for info in self.results():
                self.templates = [t for t in self.templates if t["signature"] != info["signature"]]
                self.templates.append(
                    dict(
                        name=f"{info['name']} 的表头格式",
                        signature=info["signature"],
                        kind=info["kind"],
                        mapping=info["mapping"],
                        direction_rule=info["direction_rule"],
                        note="导入时由分析人员确认",
                        confirmed=__import__("datetime").datetime.now().isoformat(timespec="seconds"),
                    )
                )
            importer.save_templates(self.templates)
        self.accept()


FIELD_NAMES = {
    "time": "时间",
    "own_id": "本人号码/卡号",
    "peer_id": "对方号码/卡号",
    "direction": "方向",
    "duration": "通话时长",
    "own_name": "本人姓名/户名",
    "peer_name": "对方姓名/户名",
    "service": "业务类型",
    "own_home": "本人号码归属地",
    "peer_home": "对方号码归属地",
    "place": "通话地/交易地点",
    "lac": "LAC 位置区",
    "cell": "基站/小区",
    "imei": "IMEI 设备号",
    "amount": "交易金额",
    "balance": "账户余额",
    "method": "交易方式",
    "summary": "摘要",
    "own_bank": "本人开户行",
    "peer_bank": "对方开户行",
    "currency": "币种",
    "serial": "交易流水号",
    "channel": "交易渠道",
}


class ImportPage(Page):
    key = "import"
    title = "数据导入"
    subtitle = "添加话单或银行流水 Excel；自动识别列，保存模板，原文件只读"

    def __init__(self, app):
        super().__init__(app)
        self.add_action(
            button("恢复示例数据", self.reset_sample, tip="清空工作区并重新载入随包的 13 份示例表")
        )
        self.add_action(button("移除所选文件", self.remove_selected))
        self.add_action(button("添加 Excel 文件…", self.add_files, "primary"))
        self.main_table = DataTable(title="已导入文件")
        self.root.addWidget(self.main_table, 3)
        bottom = QHBoxLayout()
        box = QGroupBox("双边自动匹配规则")
        form = QFormLayout(box)
        self.call_s = QSpinBox()
        self.call_s.setRange(0, 3600)
        self.dur_s = QSpinBox()
        self.dur_s.setRange(0, 600)
        self.fund_s = QSpinBox()
        self.fund_s.setRange(0, 86400 * 3)
        st = self.ws.settings
        self.call_s.setValue(st.call_seconds)
        self.dur_s.setValue(st.duration_seconds)
        self.fund_s.setValue(st.fund_seconds)
        for w in (self.call_s, self.dur_s, self.fund_s):
            w.setSuffix(" 秒")
        form.addRow("通话起始时间相差不超过", self.call_s)
        form.addRow("通话时长相差不超过", self.dur_s)
        form.addRow("同金额交易时间相差不超过", self.fund_s)
        form.addRow(
            label("同一通话/交易在双方文件中各有一行时合并为一个事件；差异保留并提示。", "muted", True)
        )
        form.addRow(button("按新规则重新匹配", self.rematch))
        bottom.addWidget(box, 1)
        tbox = QGroupBox("列映射模板")
        tl = QVBoxLayout(tbox)
        self.templates = DataTable(search=False, export=False)
        tl.addWidget(self.templates)
        tl.addLayout(hbox(None, button("删除所选模板", self.delete_template)))
        bottom.addWidget(tbox, 2)
        self.root.addLayout(bottom, 2)

    def refresh(self):
        cols = [
            ("文件", lambda f: f["name"]),
            ("类型", lambda f: "话单" if f["kind"] == "calls" else "账单"),
            ("人物标签", lambda f: f["owner"]),
            ("行数", lambda f: f["rows"], lambda f: f["rows"], True),
            ("方向规则", lambda f: "金额符号（模板）" if f["direction_rule"] == "amount_sign" else "方向列"),
            ("SHA-256", lambda f: f["sha256"][:16] + "…"),
            ("导入时间", lambda f: f["imported_at"]),
            ("路径", lambda f: f["path"]),
        ]
        self.main_table.set_rows(
            list(self.ws.files.values()), cols, widths=[200, 50, 90, 60, 120, 140, 150, 300]
        )
        tcols = [
            ("名称", lambda t: t["name"]),
            ("类型", lambda t: "话单" if t["kind"] == "calls" else "账单"),
            ("方向规则", lambda t: "金额符号" if t.get("direction_rule") == "amount_sign" else "方向列"),
            ("说明", lambda t: t.get("note", "")),
            ("确认", lambda t: t.get("confirmed", "")),
        ]
        self.templates.set_rows(importer.load_templates(), tcols, widths=[220, 50, 80, 300, 140])

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择话单或账单 Excel", str(Path.home()), "Excel 工作簿 (*.xlsx)"
        )
        if not paths:
            return
        self.import_paths(paths)

    def import_paths(self, paths, dialog=True):
        d = ImportDialog(paths, self)
        if dialog and d.exec() != QDialog.Accepted:
            return 0
        self.app.busy(True)
        try:
            n = self.ws.import_inspections(d.results())
        finally:
            self.app.busy(False)
        self.app.data_changed(f"已导入 {len(paths)} 个文件，{n:,} 条记录")
        return n

    def remove_selected(self):
        f = self.main_table.current()
        if not f:
            return
        if (
            QMessageBox.question(
                self, "移除文件", f"从工作区移除 {f['name']} 的 {f['rows']} 条记录？\n原始 Excel 不受影响。"
            )
            == QMessageBox.Yes
        ):
            self.ws.remove_file(f["path"])
            self.app.data_changed(f"已移除 {f['name']}")

    def reset_sample(self):
        if (
            QMessageBox.question(self, "恢复示例数据", "清空当前工作区并重新载入随包示例数据？")
            == QMessageBox.Yes
        ):
            self.app.busy(True)
            try:
                self.ws.reset_to_sample()
            finally:
                self.app.busy(False)
            self.app.data_changed("已恢复示例数据")

    def rematch(self):
        st = self.ws.settings
        st.call_seconds, st.duration_seconds, st.fund_seconds = (
            self.call_s.value(),
            self.dur_s.value(),
            self.fund_s.value(),
        )
        self.ws.reload()
        self.app.data_changed(
            f"已按新规则重新匹配：{sum(len(e['records']) == 2 for e in self.ws.events)} 组双边事件"
        )

    def delete_template(self):
        t = self.templates.current()
        if t:
            importer.save_templates(
                [x for x in importer.load_templates() if x["signature"] != t["signature"]]
            )
            self.refresh()


# ====================================================================== cleaning


class CleaningPage(Page):
    key = "cleaning"
    title = "数据清洗与核对"
    subtitle = "全部来源记录的格式规范化结果；疑点保留原值，不自动修正或合并"

    def __init__(self, app):
        super().__init__(app)
        self.add_action(button("导出清洗结果…", self.export, "primary", "Excel 五张表或 CSV 数据包"))
        self.filters = QListWidget()
        self.filters.setMaximumWidth(240)
        self.filters.currentRowChanged.connect(self.apply_filter)
        self.main_table = DataTable(record_columns(), title="来源记录")
        self.main_table.set_warn(lambda r: bool(r["issues"]))
        self.main_table.selected.connect(self.show_detail)
        self.main_table.activated.connect(lambda r: EvidenceDialog(self.ws, [r], "原始字段", self).exec())
        self.detail = InfoPanel()
        self.root.addWidget(
            splitter(H, self.filters, self.main_table, self.detail, sizes=[220, 900, 360], stretch=[0, 3, 1]),
            1,
        )
        self.entries = []

    def refresh(self):
        s = self.scope()
        recs = [
            r
            for r in self.ws.records
            if r["kind"] in s["kinds"] and (not s["person"] or r["owner"] == s["person"])
        ]
        self.scoped = recs
        issues = Counter(i for r in recs for i in r["issues"])
        two = {r for e in self.ws.events if "双边差异" in e["issues"] for r in e["records"]}
        self.entries = [("全部记录", lambda r: True), ("⚠ 需核对", lambda r: bool(r["issues"]))]
        self.entries += [
            (f"   {k}", (lambda k: lambda r: k in r["issues"])(k)) for k, _ in issues.most_common()
        ]
        self.entries += [
            ("双边存在差异", lambda r: r["id"] in two),
            ("ℹ 按导入模板规则处理", lambda r: bool(r.get("notes"))),
            ("无格式问题", lambda r: not r["issues"]),
        ]
        self.filters.blockSignals(True)
        current = self.filters.currentRow()
        self.filters.clear()
        for name, fn in self.entries:
            n = sum(1 for r in recs if fn(r))
            item = QListWidgetItem(f"{name}  {n:,}")
            help_text = ISSUE_HELP.get(name.strip())
            if help_text:
                item.setToolTip(help_text)
            self.filters.addItem(item)
        self.filters.blockSignals(False)
        self.filters.setCurrentRow(current if 0 <= current < len(self.entries) else 1)
        self.set_subtitle(
            f"{s['person'] or '全部人物'} · {len(recs):,} 条来源记录 · 疑点保留原值，不自动修正或合并"
        )

    def apply_filter(self, i):
        if i < 0 or i >= len(self.entries):
            return
        name, fn = self.entries[i]
        rows = [r for r in self.scoped if fn(r)]
        self.main_table.title.setText(name.strip())
        self.main_table.set_rows(rows, widths=RECORD_WIDTHS)
        self.main_table.select_first()

    def show_detail(self, r):
        if not r:
            return
        esc = html.escape
        parts = [
            f"<h3 style='margin:0'>{esc(r['owner'])} · {esc(r['file'])}</h3><p style='color:{theme.INK_2}'>{esc(r['sheet'])} 第 {r['row']} 行</p>"
        ]
        for issue in r["issues"]:
            parts.append(
                f"<p><b style='color:{theme.WARN}'>⚠ {esc(issue)}</b><br>{esc(ISSUE_HELP.get(issue, ''))}</p>"
            )
        for n in r.get("notes", []):
            parts.append(f"<p>ℹ {esc(n)}</p>")
        eid = self.ws.event_of_record.get(r["id"])
        if eid:
            e = self.ws.event_by_id[eid]
            parts.append(
                f"<p><b>匹配</b>：{esc(e['status'])}"
                + ("<br>" + "<br>".join(esc(n) for n in e["notes"]) if e["notes"] else "")
                + "</p>"
            )
        parts.append("<hr><b>规范化结果</b><br>")
        parts.append(
            f"时间：{esc(r['time'] or '无法解析')}<br>方向：{esc(r.get('raw_direction') or '—')}<br>"
        )
        if r["kind"] == "calls":
            parts.append(f"时长：{r['duration'] if r['duration'] is not None else '无法解析'} 秒<br>")
        else:
            parts.append(
                f"金额：{esc(r.get('amount') or '无法规范化')} {esc(r.get('currency') or '币种缺失')}<br>"
            )
        parts.append("<hr><b>原始字段</b><br>")
        for k, c in r["raw"].items():
            parts.append(
                f"<span style='color:{theme.INK_2}'>{esc(c['cell'])}</span> {esc(k)}：{esc('（空）' if c['value'] is None else str(c['value']))}<br>"
            )
        self.detail.show_html("".join(parts))

    def export(self):
        from cleaning_model import clean_batch
        from cleaning_ui import ExportDialog

        recs = self.scoped
        if not recs:
            return
        self.app.busy(True)
        try:
            groups = [
                dict(
                    id=r["id"].replace(":", "-"),
                    kind=r["kind"],
                    sources=[
                        dict(
                            file=r["file"],
                            path=r["path"],
                            sha256=r["sha256"],
                            sheet=r["sheet"],
                            row=r["row"],
                            raw=importer.alias_raw(
                                r["raw"], r["kind"], importer.guess_mapping(r["kind"], list(r["raw"]))
                            ),
                        )
                    ],
                )
                for r in recs
            ]
            result = clean_batch(dict(groups=groups, files={r["path"]: r["sha256"] for r in recs}))
            by_src = {(r["path"], r["row"], r["sheet"]): r for r in recs}
            for c in result["records"]:
                src = by_src.get((c["path"], c["row"], c["sheet"]))
                if src and src.get("notes"):
                    c["issues"] = [i for i in c["issues"] if i not in ("方向无法识别", "负金额待核")]
                    c["status"] = "已规范化（模板规则）" if not c["issues"] else c["status"]
                    result["issues"] = [
                        i
                        for i in result["issues"]
                        if not (i["record_id"] == c["id"] and i["issue"] in ("方向无法识别", "负金额待核"))
                    ]
                    result["changes"].append(
                        dict(
                            record_id=c["id"],
                            file=c["file"],
                            sheet=c["sheet"],
                            row=c["row"],
                            cell="",
                            field="方向",
                            before=c["direction"] or "（空）",
                            after=src["raw_direction"],
                            rule="导入模板：金额符号推定方向（负数＝转出）",
                        )
                    )
            result["summary"]["issue_records"] = sum(bool(c["issues"]) for c in result["records"])
            result["summary"]["issues"] = len(result["issues"])
        finally:
            self.app.busy(False)
        ExportDialog(result, self).exec()
