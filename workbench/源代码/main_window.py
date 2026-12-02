"""Single-window workbench shell: global filter bar, page navigation, shortcuts, snapshots and reports."""

import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import report
import theme
from app_paths import writable_dir
from pages_analysis import (
    ChartsPage,
    ContactsPage,
    LocationPage,
    PatternsPage,
    RelationsPage,
    TimelinePage,
    TracePage,
)
from pages_data import CleaningPage, ImportPage, OverviewPage
from widgets import button, label
from workspace import Workspace

NAV = [
    ("数据", [("overview", "概览"), ("import", "数据导入"), ("cleaning", "数据清洗")]),
    (
        "分析",
        [
            ("relations", "关系图谱"),
            ("trace", "资金追踪"),
            ("timeline", "时间线"),
            ("patterns", "模式检测"),
            ("contacts", "共同联系人"),
            ("location", "位置与设备"),
            ("charts", "统计图表"),
        ],
    ),
]
PAGES = [
    OverviewPage,
    ImportPage,
    CleaningPage,
    RelationsPage,
    TracePage,
    TimelinePage,
    PatternsPage,
    ContactsPage,
    LocationPage,
    ChartsPage,
]

HELP = """<h3>颜色与符号</h3>
<p><b style='color:#6a4ce2'>紫色</b> 通信（话单）　<b style='color:#008a17'>绿色</b> 资金（账单）<br>
统计图中：<b style='color:#00b894'>青绿</b> 转入/呼入　<b style='color:#257de0'>蓝色</b> 转出/呼出　<b style='color:#9c9c9c'>灰色</b> 方向待核<br>
<b style='color:#c98a00'>⚠ 琥珀色</b> 需核对（不单靠颜色，总带 ⚠ 标记）　虚线：身份候选匹配或折叠的长尾对象<br>
灰色方框：账单中没有对手账号的现金存取、费用利息等</p>
<h3>快捷键</h3>
<p>Ctrl+1 … Ctrl+0　切换页面<br>Ctrl+F　搜索当前表格<br>Alt+←　返回上一个视图<br>Ctrl+S　保存分析快照<br>Ctrl+O　打开分析快照<br>Ctrl+E　导出分析报告<br>F5　重新计算当前页面</p>
<h3>常用操作</h3>
<p>双击人物：设为分析对象　右键：更多操作（追踪资金、时间线等）<br>单击连线：只看这两者之间的事件　时间轴上拖动：只看该时间段<br>
所有统计都可回溯到源文件、工作表和行号；原始 Excel 只读。</p>"""


class MainWindow(QMainWindow):
    def __init__(self, ws=None, start_page="overview"):
        super().__init__()
        self.setWindowTitle("通联资金分析工作台")
        self.resize(1600, 960)
        self.setMinimumSize(1200, 760)
        self.ws = ws or Workspace()
        self.history = []
        self.guard = False
        root = QWidget()
        root.setObjectName("plane")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.build_topbar())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, 1)
        body.addWidget(self.build_nav())
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.pages = {}
        for cls in PAGES:
            page = cls(self)
            self.pages[cls.key] = page
            self.stack.addWidget(page)
        self.statusBar().showMessage(self.data_summary())
        self.install_shortcuts()
        self.go(start_page, record=False)

    # ------------------------------------------------------------ layout
    def build_topbar(self):
        bar = QWidget()
        bar.setObjectName("topbar")
        bar.setFixedHeight(64)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 6, 16, 6)
        lay.setSpacing(10)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.addWidget(label("通联资金分析工作台", "brand"))
        self.case_label = label("", "brandsub")
        brand.addWidget(self.case_label)
        lay.addLayout(brand)
        lay.addSpacing(18)
        lay.addWidget(label("分析对象", "muted"))
        self.person = QComboBox()
        self.person.setMinimumWidth(150)
        self.person.setToolTip("所有页面共用的分析对象；双击图中人物也可切换")
        lay.addWidget(self.person)
        lay.addWidget(label("日期", "muted"))
        self.start = QDateEdit()
        self.end = QDateEdit()
        for d in (self.start, self.end):
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd")
        lay.addWidget(self.start)
        lay.addWidget(label("至", "muted"))
        lay.addWidget(self.end)
        self.all_time = button("全部时间", self.reset_dates, tip="恢复为数据的完整时间范围")
        lay.addWidget(self.all_time)
        lay.addSpacing(8)
        self.calls = QCheckBox("通信")
        self.funds = QCheckBox("资金")
        self.calls.setStyleSheet(f"QCheckBox{{color:{theme.CALLS};font-weight:600}}")
        self.funds.setStyleSheet(f"QCheckBox{{color:{theme.FUNDS};font-weight:600}}")
        for c in (self.calls, self.funds):
            c.setChecked(True)
            lay.addWidget(c)
        lay.addStretch()
        self.back_button = button("← 返回", self.back, tip="返回上一个视图（Alt+←）")
        self.back_button.setEnabled(False)
        lay.addWidget(self.back_button)
        snap = QToolButton()
        snap.setText("快照")
        snap.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(snap)
        m.addAction("保存当前分析快照…\tCtrl+S", self.save_snapshot)
        m.addAction("打开分析快照…\tCtrl+O", self.open_snapshot)
        snap.setMenu(m)
        lay.addWidget(snap)
        lay.addWidget(button("导出报告", self.export_report, "primary", "生成可打印的 HTML 报告（Ctrl+E）"))
        helpb = QToolButton()
        helpb.setText("帮助")
        helpb.setPopupMode(QToolButton.InstantPopup)
        hm = QMenu(helpb)
        hm.addAction("颜色、符号与快捷键…\tF1", self.show_help)
        hm.addAction("旧版 17 条样本演示", self.open_legacy_demo)
        helpb.setMenu(hm)
        lay.addWidget(helpb)
        self.fill_filters()
        self.person.currentIndexChanged.connect(self.scope_changed)
        self.start.dateChanged.connect(self.scope_changed)
        self.end.dateChanged.connect(self.scope_changed)
        self.calls.toggled.connect(self.scope_changed)
        self.funds.toggled.connect(self.scope_changed)
        return bar

    def build_nav(self):
        nav = QWidget()
        nav.setObjectName("nav")
        nav.setFixedWidth(168)
        lay = QVBoxLayout(nav)
        lay.setContentsMargins(0, 6, 0, 10)
        lay.setSpacing(0)
        self.nav = {}
        n = 1
        for group, items in NAV:
            lay.addWidget(QLabel(group))
            for key, text in items:
                b = QPushButton(f"{text}")
                b.setCheckable(True)
                b.setToolTip(f"Ctrl+{n % 10}")
                b.clicked.connect(lambda checked=False, k=key: self.go(k))
                lay.addWidget(b)
                self.nav[key] = b
                n += 1
        lay.addStretch()
        self.nav_note = QLabel("")
        self.nav_note.setWordWrap(True)
        lay.addWidget(self.nav_note)
        return nav

    def install_shortcuts(self):
        keys = [k for _, items in NAV for k, _ in items]
        for i, key in enumerate(keys[:10]):
            QShortcut(QKeySequence(f"Ctrl+{(i + 1) % 10}"), self, activated=lambda k=key: self.go(k))
        QShortcut(QKeySequence("Alt+Left"), self, activated=self.back)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save_snapshot)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_snapshot)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.export_report)
        QShortcut(QKeySequence("F1"), self, activated=self.show_help)
        QShortcut(QKeySequence("F5"), self, activated=self.refresh_current)
        QShortcut(QKeySequence.Find, self, activated=self.focus_search)

    def focus_search(self):
        """Ctrl+F: search box of the table that has focus, otherwise the page's main table."""
        from widgets import DataTable

        w = QApplication.focusWidget()
        while w is not None and not isinstance(w, DataTable):
            w = w.parentWidget()
        if w is not None and w.search.isVisible():
            w.focus_search()
        else:
            self.current_page().focus_search()

    # ------------------------------------------------------------ scope
    def fill_filters(self):
        self.guard = True
        current = self.person.currentData() if self.person.count() else ""
        self.person.clear()
        self.person.addItem("全部人物", "")
        for p in self.ws.people:
            self.person.addItem(p, p)
        self.person.setCurrentIndex(max(0, self.person.findData(current)))
        a, b = self.ws.date_span()
        old = getattr(self, "span", None)
        current = (self.start.date().toString("yyyy-MM-dd"), self.end.date().toString("yyyy-MM-dd"))
        self.span = (a, b)
        if old is None or current == old:
            # first start, or the user was looking at everything: follow the data's full span
            self.start.setDate(QDate.fromString(a, "yyyy-MM-dd"))
            self.end.setDate(QDate.fromString(b, "yyyy-MM-dd"))
        elif a < current[0] or b > current[1]:
            self.status(f"数据时间范围为 {a} 至 {b}，超出当前日期筛选；点“全部时间”查看全部。", 15000)
        self.case_label.setText(
            f"{len(self.ws.files)} 份源表 · {len(self.ws.records):,} 条记录 · {len(self.ws.people)} 人 · {self.ws.store.meta('origin', '自定义数据')}"
        )
        self.guard = False

    def scope(self):
        kinds = [k for k, c in (("calls", self.calls), ("funds", self.funds)) if c.isChecked()]
        return dict(
            person=self.person.currentData() or "",
            start=self.start.date().toString("yyyy-MM-dd"),
            end=self.end.date().toString("yyyy-MM-dd"),
            kinds=kinds,
        )

    def scope_changed(self, *_):
        if self.guard:
            return
        s = self.scope()
        if s["start"] > s["end"]:
            self.status("开始日期晚于结束日期，请调整。")
            return
        if not s["kinds"]:
            self.status("请至少选择“通信”或“资金”中的一项。")
            return
        for page in self.pages.values():
            page.on_scope_changed()
        self.statusBar().showMessage(self.data_summary())

    def set_person(self, name, record=True):
        if record:
            self.remember()
        i = self.person.findData(name)
        if i >= 0:
            self.person.setCurrentIndex(i)

    def open_person(self, name, page):
        self.remember()
        self.set_person(name, record=False)
        self.go(page, record=False)

    def reset_dates(self):
        self.guard = True
        self.start.setDate(QDate.fromString(self.span[0], "yyyy-MM-dd"))
        self.guard = False
        self.end.setDate(QDate.fromString(self.span[1], "yyyy-MM-dd"))

    def set_dates(self, a, b):
        self.guard = True
        self.start.setDate(QDate.fromString(a[:10], "yyyy-MM-dd"))
        self.guard = False
        self.end.setDate(QDate.fromString(b[:10], "yyyy-MM-dd"))

    # ------------------------------------------------------------ navigation
    def current_page(self):
        return self.stack.currentWidget()

    def current_key(self):
        return self.current_page().key if self.stack.count() and self.current_page() else ""

    def remember(self):
        state = (self.current_key(), self.scope())
        if state[0] and (not self.history or self.history[-1] != state):
            self.history.append(state)
            self.history = self.history[-30:]
        self.back_button.setEnabled(bool(self.history))

    def go(self, key, record=True, **kw):
        if key not in self.pages:
            return
        if record and key != self.current_key():
            self.remember()
        page = self.pages[key]
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.stack.setCurrentWidget(page)
        if key == "trace" and (kw.get("start") or kw.get("direction")):
            page.configure(kw.get("start"), kw.get("direction"))
        page.refresh_if_needed()

    def back(self):
        if not self.history:
            return
        key, scope = self.history.pop()
        self.guard = True
        self.person.setCurrentIndex(max(0, self.person.findData(scope["person"])))
        self.start.setDate(QDate.fromString(scope["start"], "yyyy-MM-dd"))
        self.end.setDate(QDate.fromString(scope["end"], "yyyy-MM-dd"))
        self.calls.setChecked("calls" in scope["kinds"])
        self.funds.setChecked("funds" in scope["kinds"])
        self.guard = False
        self.scope_changed()
        self.go(key, record=False)
        self.back_button.setEnabled(bool(self.history))

    def refresh_current(self):
        page = self.current_page()
        page.dirty = True
        page.refresh_if_needed()

    # ------------------------------------------------------------ services for pages
    def busy(self, on):
        if on:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()

    def status(self, text, ms=8000):
        self.statusBar().showMessage(text, ms)

    def warn(self, title, text):
        QMessageBox.warning(self, title, text)

    def data_summary(self):
        s = self.scope()
        return f"当前范围：{s['person'] or '全部人物'} · {s['start']} 至 {s['end']} · 原始文件只读 · F1 查看颜色与快捷键"

    def data_changed(self, message=""):
        self.fill_filters()
        for page in self.pages.values():
            page.on_data_changed()
        if message:
            self.status(message)

    def export_dir(self):
        return writable_dir("报告导出")

    # ------------------------------------------------------------ snapshots
    def snapshot_dir(self):
        d = writable_dir("工作区") / "分析快照"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_snapshot(self, name=None, note=None):
        if name is None:
            name, ok = QInputDialog.getText(
                self,
                "保存分析快照",
                "快照名称：",
                text=f"{self.current_page().title} {datetime.now():%m-%d %H%M}",
            )
            if not ok or not name.strip():
                return None
            note, ok = QInputDialog.getMultiLineText(self, "保存分析快照", "备注（可选，会写入报告）：")
            if not ok:
                note = ""
        data = dict(
            name=name.strip(),
            note=note or "",
            created=datetime.now().isoformat(timespec="seconds"),
            page=self.current_key(),
            scope=self.scope(),
            state=self.current_page().snapshot(),
        )
        safe = "".join(c for c in data["name"] if c not in '\\/:*?"<>|')
        path = self.snapshot_dir() / f"{datetime.now():%Y%m%d_%H%M%S}_{safe}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.last_note = data["note"]
        self.status(f"已保存快照：{data['name']}")
        return path

    def open_snapshot(self):
        files = sorted(self.snapshot_dir().glob("*.json"), reverse=True)
        if not files:
            QMessageBox.information(self, "分析快照", "还没有保存过快照。在任意页面按 Ctrl+S 保存当前视图。")
            return
        d = QDialog(self)
        d.setWindowTitle("打开分析快照")
        d.resize(560, 420)
        lay = QVBoxLayout(d)
        lst = QListWidget()
        for f in files:
            data = json.loads(f.read_text(encoding="utf-8"))
            it = QListWidgetItem(
                f"{data['name']}    ·  {data['created'][:16]}  ·  {data['scope']['person'] or '全部人物'}"
                + (f"\n    {data['note']}" if data["note"] else "")
            )
            it.setData(Qt.UserRole, str(f))
            lst.addItem(it)
        lst.itemDoubleClicked.connect(lambda *_: d.accept())
        lay.addWidget(lst)
        lay.addWidget(button("打开", d.accept, "primary"))
        if d.exec() == QDialog.Accepted and lst.currentItem():
            self.restore_snapshot(Path(lst.currentItem().data(Qt.UserRole)))

    def restore_snapshot(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.remember()
        s = data["scope"]
        self.guard = True
        self.person.setCurrentIndex(max(0, self.person.findData(s["person"])))
        self.start.setDate(QDate.fromString(s["start"], "yyyy-MM-dd"))
        self.end.setDate(QDate.fromString(s["end"], "yyyy-MM-dd"))
        self.calls.setChecked("calls" in s["kinds"])
        self.funds.setChecked("funds" in s["kinds"])
        self.guard = False
        self.scope_changed()
        page = self.pages.get(data["page"])
        if page:
            page.restore(data.get("state", {}))
            page.dirty = True
            self.go(data["page"], record=False)
        self.last_note = data.get("note", "")
        self.status(f"已打开快照：{data['name']}")

    # ------------------------------------------------------------ report & help
    def export_report(self, path=None, open_after=True):
        self.busy(True)
        try:
            relations = self.pages["relations"]
            if relations.dirty:
                relations.refresh()
                relations.dirty = False
            images = [
                (
                    "关系图谱（当前范围）",
                    report.png_data(relations.graph if relations.graph.width() > 10 else None),
                )
            ]
            trace = self.pages["trace"]
            if trace.result:
                images.append(("资金追踪路径图", report.png_data(trace.graph)))
            body = report.build(self.ws, self.scope(), images, getattr(self, "last_note", ""), trace.result)
            path = Path(path) if path else self.export_dir() / f"分析报告_{datetime.now():%Y%m%d_%H%M%S}.html"
            path.write_text(body, encoding="utf-8")
        finally:
            self.busy(False)
        self.status(f"报告已导出：{path}")
        if open_after:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        return path

    def show_help(self):
        box = QMessageBox(self)
        box.setWindowTitle("颜色、符号与快捷键")
        box.setTextFormat(Qt.RichText)
        box.setText(HELP)
        box.exec()

    def open_legacy_demo(self):
        from demo_app import Main

        self.legacy = Main()
        self.legacy.showMaximized()


def main(argv=None):
    import sys

    from PySide6.QtGui import QFont, QFontDatabase

    argv = argv if argv is not None else sys.argv
    app = QApplication.instance() or QApplication(argv)
    app.setStyle("Fusion")
    for p in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"]:
        QFontDatabase.addApplicationFont(p)
    app.setFont(QFont(theme.FONT, 10))
    app.setStyleSheet(theme.STYLE)
    start = "charts" if "--charts" in argv else "cleaning" if "--cleaning" in argv else "overview"
    w = MainWindow(start_page=start)
    w.showMaximized()
    return app.exec()
