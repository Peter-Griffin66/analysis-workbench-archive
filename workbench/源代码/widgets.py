"""Reusable UI pieces: searchable/sortable tables, cards, evidence dialogs."""

import csv
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableView,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import theme
from analysis import money

SORT = Qt.UserRole + 1
ROW = Qt.UserRole + 2


def label(text="", name="", wrap=False, rich=False):
    """Labels show text literally unless ``rich`` is set (only for markup written in this program)."""
    w = QLabel(text)
    w.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, callback=None, name="", tip=""):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if callback:
        b.clicked.connect(callback)
    if tip:
        b.setToolTip(tip)
    return b


def hbox(*widgets, margins=(0, 0, 0, 0), spacing=8, stretch_at=None):
    lay = QHBoxLayout()
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for i, w in enumerate(widgets):
        if i == stretch_at:
            lay.addStretch()
        if w is None:
            lay.addStretch()
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    return lay


class Card(QFrame):
    def __init__(self, caption, value="—", note=""):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        self.caption = label(caption, "cardcap")
        self.value = label(value, "cardvalue")
        self.note = label(note, "muted", True)
        lay.addWidget(self.caption)
        lay.addWidget(self.value)
        lay.addWidget(self.note)

    def set(self, value, note=None):
        self.value.setText(value)
        if note is not None:
            self.note.setText(note)


# ---------------------------------------------------------------- table


class RowsModel(QAbstractTableModel):
    """Generic read-only model: rows are any objects, columns are (title, getter[, sort getter])."""

    def __init__(self, columns=()):
        super().__init__()
        self.columns = list(columns)
        self.rows = []
        self.warn = lambda row: False

    def set_rows(self, rows, columns=None):
        self.beginResetModel()
        if columns is not None:
            self.columns = list(columns)
        self.rows = list(rows)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.columns[section][0]
        return None

    def value(self, row, col):
        try:
            v = self.columns[col][1](row)
        except (KeyError, TypeError, ValueError, AttributeError):
            v = ""
        return "" if v is None else v

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        if role == Qt.DisplayRole:
            return str(self.value(row, index.column()))
        if role == Qt.ToolTipRole:
            return theme.tip(self.value(row, index.column()))
        if role == SORT:
            col = self.columns[index.column()]
            v = col[2](row) if len(col) > 2 else self.value(row, index.column())
            if isinstance(v, Decimal):
                return float(v)
            return v if isinstance(v, (int, float)) else str(v)
        if role == ROW:
            return row
        if role == Qt.ForegroundRole and self.warn(row):
            return QColor(theme.WARN)
        if role == Qt.TextAlignmentRole and len(self.columns[index.column()]) > 3:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None


class DataTable(QWidget):
    """Table with search box, row count, sorting, CSV export and an optional context menu."""

    activated = Signal(object)
    selected = Signal(object)

    def __init__(self, columns=(), title="", search=True, export=True):
        super().__init__()
        self.model = RowsModel(columns)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setSortRole(SORT)
        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setAlternatingRowColors(True)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(26)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.setWordWrap(False)
        self.view.doubleClicked.connect(lambda i: self.activated.emit(i.data(ROW)))
        self.view.selectionModel().currentRowChanged.connect(
            lambda cur, prev: self.selected.emit(cur.data(ROW)) if cur.isValid() else None
        )
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.menu_builder = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        top = QHBoxLayout()
        self.title = label(title, "h2")
        self.count = label("", "muted")
        top.addWidget(self.title)
        top.addWidget(self.count)
        top.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索当前表格…  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(260)
        self.search.textChanged.connect(self._filter)
        self.search.setVisible(search)
        top.addWidget(self.search)
        self.export_button = button("导出 CSV", self.export_csv, tip="导出当前筛选后的表格")
        self.export_button.setVisible(export)
        top.addWidget(self.export_button)
        lay.addLayout(top)
        lay.addWidget(self.view, 1)

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def set_rows(self, rows, columns=None, widths=None):
        self.model.set_rows(rows, columns)
        self.view.horizontalHeader().setSortIndicator(
            -1, Qt.AscendingOrder
        )  # keep source order until the user sorts
        if widths:
            for i, w in enumerate(widths):
                self.view.setColumnWidth(i, w)
        self._update_count()

    def set_warn(self, fn):
        self.model.warn = fn

    def _filter(self, text):
        self.proxy.setFilterFixedString(text)
        self._update_count()

    def _update_count(self):
        shown, total = self.proxy.rowCount(), self.model.rowCount()
        self.count.setText(f"{shown:,} 条" if shown == total else f"{shown:,} / {total:,} 条")

    def rows(self):
        return [self.proxy.index(i, 0).data(ROW) for i in range(self.proxy.rowCount())]

    def current(self):
        i = self.view.currentIndex()
        return i.data(ROW) if i.isValid() else None

    def select_first(self):
        if self.proxy.rowCount():
            self.view.selectRow(0)

    def _menu(self, pos):
        if not self.menu_builder:
            return
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return
        menu = QMenu(self)
        self.menu_builder(menu, idx.data(ROW))
        if not menu.isEmpty():
            menu.exec(self.view.viewport().mapToGlobal(pos))

    def export_csv(self):
        from PySide6.QtWidgets import QMessageBox

        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出 CSV",
            str(Path.home() / "表格导出.csv"),
            "CSV (*.csv)",
            options=QFileDialog.DontConfirmOverwrite,
        )
        if not path:
            return
        try:
            n = self.write_csv(path)
        except FileExistsError:
            QMessageBox.information(
                self, "导出 CSV", f"文件已存在，为避免覆盖已有证据文件，请换一个文件名：\n{path}"
            )
        except OSError as error:
            QMessageBox.warning(self, "导出 CSV", f"无法写入文件：\n{path}\n\n{error}")
        else:
            QMessageBox.information(self, "导出 CSV", f"已导出 {n:,} 行：\n{path}")

    def write_csv(self, path):
        """Write the rows currently shown (after search/sort). Never overwrites an existing file."""
        cols = self.model.columns
        with open(path, "x", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([c[0] for c in cols])
            for i in range(self.proxy.rowCount()):
                row = self.proxy.index(i, 0).data(ROW)
                w.writerow([csv_safe(self.model.value(row, c)) for c in range(len(cols))])
        return self.proxy.rowCount()


def csv_safe(v):
    s = str(v)
    if s.lstrip().startswith(("=", "+", "-", "@")) or (s.isdigit() and (len(s) >= 12 or s.startswith("0"))):
        return "'" + s
    return s


# ---------------------------------------------------------------- formatting helpers for records/events


def event_value(e):
    if e["kind"] == "calls":
        return f"{e['duration']} 秒" if e["duration"] is not None else "时长待核"
    if e["amount"] is None:
        return "金额待核"
    return f"{Decimal(e['amount']):,.2f} {e['currency'] or '币种缺失'}"


def event_columns(ws):
    return [
        ("时间", lambda e: e["time"]),
        ("类别", lambda e: theme.KIND_NAME[e["kind"]]),
        ("发起方", lambda e: ws.label(e["src"])),
        ("接收方", lambda e: ws.label(e["dst"])),
        (
            "数值",
            event_value,
            lambda e: float(e["amount"] or 0) if e["kind"] == "funds" else (e["duration"] or 0),
            True,
        ),
        ("来源", lambda e: f"{len(e['records'])} 条", lambda e: len(e["records"])),
        ("匹配状态", lambda e: e["status"]),
        ("核对提示", lambda e: "⚠ " + "；".join(e["issues"]) if e["issues"] else "—"),
    ]


EVENT_WIDTHS = [150, 48, 170, 170, 150, 50, 150, 200]


def record_value(r):
    if r["kind"] == "calls":
        return f"{r['duration']} 秒" if r["duration"] is not None else "时长待核"
    if r.get("amount") is None:
        return "金额待核"
    return f"{Decimal(r['amount']):,.2f} {r.get('currency') or '币种缺失'}"


DIRECTION_TEXT = {"in": "转入/被叫", "out": "转出/主叫", "unknown": "方向待核"}


def record_columns():
    return [
        ("时间", lambda r: r["time"] or "时间无法解析"),
        ("人物 / 文件标签", lambda r: r["owner"]),
        ("类别", lambda r: theme.KIND_NAME[r["kind"]]),
        ("方向", lambda r: r.get("raw_direction") or DIRECTION_TEXT[r["direction"]]),
        (
            "对手",
            lambda r: (r.get("peer_name") + " / " if r.get("peer_name") else "")
            + (r.get("peer_id") or r.get("category") or "对手缺失"),
        ),
        (
            "数值",
            record_value,
            lambda r: float(r.get("amount") or 0) if r["kind"] == "funds" else (r["duration"] or 0),
            True,
        ),
        ("来源文件", lambda r: r["file"]),
        ("行", lambda r: r["row"], lambda r: r["row"]),
        (
            "核对提示",
            lambda r: (
                "⚠ " + "；".join(r["issues"])
                if r["issues"]
                else ("ℹ " + "；".join(r.get("notes", [])) if r.get("notes") else "—")
            ),
        ),
    ]


RECORD_WIDTHS = [150, 100, 48, 90, 240, 150, 160, 44, 200]


def evidence_html(ws, records, title=""):
    esc = __import__("html").escape
    parts = [f"<h3 style='margin:0'>{esc(title)}</h3>"] if title else []
    for i, r in enumerate(records, 1):
        parts.append(
            f"<p style='margin:8px 0 2px 0'><b>来源 {i} · {esc(r['file'])}</b> · {esc(r['sheet'])} 第 {r['row']} 行</p>"
            f"<p style='margin:0;color:{theme.INK_2}'>时间 {esc(r['time'] or '无法解析')} · {esc(r.get('raw_direction') or '')} · {esc(record_value(r))}</p>"
            f"<p style='margin:0;color:{theme.INK_2}'>本人 {esc(r.get('owner_id') or '—')} · 对手 {esc(r.get('peer_name') or '')} {esc(r.get('peer_id') or r.get('category') or '—')}</p>"
        )
        if r["issues"]:
            parts.append(f"<p style='margin:0;color:{theme.WARN}'>⚠ {esc('；'.join(r['issues']))}</p>")
        for n in r.get("notes", []):
            parts.append(f"<p style='margin:0;color:{theme.INK_2}'>ℹ {esc(n)}</p>")
    return "".join(parts)


class EvidenceDialog(QDialog):
    """All raw fields of one or more source rows, with file path and checksum."""

    def __init__(self, ws, records, title="原始记录对照", parent=None, notes=()):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(label(title, "h1"))
        for n in notes:
            lay.addWidget(label("ℹ " + n, "muted", True))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        for r in records:
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.addWidget(
                label(
                    f"{r['path']}\n{r['sheet']} · 第 {r['row']} 行 · SHA-256 {r['sha256']}\n原始文件只读",
                    "muted",
                    True,
                )
            )
            for n in r.get("notes", []):
                pl.addWidget(label("ℹ " + n, "muted", True))
            if r["issues"]:
                pl.addWidget(label("⚠ " + "；".join(r["issues"]), "notice", True))
            table = DataTable(
                [
                    ("字段", lambda x: x[0]),
                    ("原始值", lambda x: "（空）" if x[1]["value"] is None else x[1]["value"]),
                    ("单元格", lambda x: x[1]["cell"]),
                    ("Excel 类型", lambda x: x[1]["type"]),
                ],
                search=False,
                export=False,
            )
            table.set_rows(list(r["raw"].items()), widths=[160, 360, 70, 80])
            pl.addWidget(table, 1)
            tabs.addTab(page, f"{r['owner']} · {r['file']}")
        lay.addLayout(hbox(None, button("关闭", self.accept)))


class InfoPanel(QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setOpenLinks(False)
        self.setMinimumWidth(260)

    def show_html(self, body):
        self.setHtml(
            f"<div style='font-family:{theme.FONT};font-size:13px;line-height:1.5;color:{theme.INK}'>{body}</div>"
        )
