"""Common page frame: header with title/subtitle/actions, lazy refresh when the global scope changes."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from widgets import label


class Page(QWidget):
    key = ""
    title = ""
    subtitle = ""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.ws = app.ws
        self.dirty = True
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(18, 14, 18, 12)
        self.root.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title_label = label(self.title, "h1")
        self.subtitle_label = label(self.subtitle, "muted", True)
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle_label)
        head.addLayout(titles, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        head.addLayout(self.actions)
        self.root.addLayout(head)

    def add_action(self, widget):
        self.actions.addWidget(widget)
        return widget

    def set_subtitle(self, text):
        self.subtitle_label.setText(text)

    # scope ------------------------------------------------------------
    def scope(self):
        return self.app.scope()

    def scope_text(self, with_kinds=True):
        s = self.scope()
        kinds = "、".join({"calls": "通信", "funds": "资金"}[k] for k in s["kinds"]) or "未选图层"
        return f"{s['person'] or '全部人物'} · {s['start']} 至 {s['end']}" + (
            f" · {kinds}" if with_kinds else ""
        )

    def on_scope_changed(self):
        self.dirty = True
        if self.isVisible():
            self.refresh_if_needed()

    def on_data_changed(self):
        self.on_scope_changed()

    def refresh_if_needed(self):
        if self.dirty:
            self.dirty = False
            self.app.busy(True)
            try:
                self.refresh()
            finally:
                self.app.busy(False)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_if_needed()

    def refresh(self):
        pass

    # snapshots ---------------------------------------------------------
    def snapshot(self):
        return {}

    def restore(self, state):
        pass

    def focus_search(self):
        table = getattr(self, "main_table", None)
        if table is not None:
            table.focus_search()


def splitter(orientation, *widgets, sizes=None, stretch=None):
    from PySide6.QtWidgets import QSplitter

    s = QSplitter(orientation)
    s.setHandleWidth(6)
    s.setChildrenCollapsible(False)
    for w in widgets:
        s.addWidget(w)
    if sizes:
        s.setSizes(sizes)
    if stretch:
        for i, f in enumerate(stretch):
            s.setStretchFactor(i, f)
    return s


H, V = Qt.Horizontal, Qt.Vertical
