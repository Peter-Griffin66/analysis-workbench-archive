"""One visual vocabulary for every page.

Colour rules (validated with a colour-vision-deficiency checker):
- Record type: calls = violet, funds = green. Used for graph edges, timeline lanes and badges.
- Direction (inside a single record type): incoming = teal, outgoing = blue, unknown = neutral grey.
- "Needs checking" is never colour alone: amber ring + a "⚠" text marker, unconfirmed matches are dashed.
- Pseudo counterparties (cash, fees, missing counterparty) are grey boxes, never a series colour.
"""

FONT = "Microsoft YaHei UI"

CALLS = "#6a4ce2"
FUNDS = "#008a17"
IN = "#00b894"
OUT = "#257de0"
UNKNOWN = "#9c9c9c"
WARN = "#c98a00"  # amber ink, readable on white
WARN_BG = "#fff4df"
CRITICAL = "#dc3c3d"
PSEUDO = "#8a96a3"

INK = "#1f2d3d"
INK_2 = "#5f6f80"
GRID = "#e7ecf1"
AXIS = "#c2cad3"
SURFACE = "#ffffff"
PLANE = "#f3f6f9"
NAV = "#1c2b3a"
NAV_ACTIVE = "#2b4a66"
ACCENT = "#257de0"

KIND_COLOR = {"calls": CALLS, "funds": FUNDS}
KIND_NAME = {"calls": "通信", "funds": "资金"}
DIRECTION_COLOR = {"in": IN, "out": OUT, "unknown": UNKNOWN}

# Sequential single-hue ramp (light -> dark blue) for heatmaps.
RAMP = ["#eef5fd", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]


def tip(text):
    """Tooltip text shown literally. Qt renders anything that looks like HTML, so data from Excel
    (names, numbers, notes) is escaped and explicitly marked as rich text."""
    import html

    return "<qt>" + html.escape(str(text)).replace("\n", "<br>") + "</qt>"


def ramp(t):
    """Map 0..1 to the sequential ramp."""
    t = max(0.0, min(1.0, t))
    return RAMP[min(len(RAMP) - 1, int(round(t * (len(RAMP) - 1))))]


STYLE = f"""
QWidget{{font-family:"{FONT}";font-size:13px;color:{INK};}}
QMainWindow,QWidget#plane{{background:{PLANE};}}
QWidget#topbar{{background:{SURFACE};border-bottom:1px solid {GRID};}}
QLabel#brand{{font-size:17px;font-weight:600;color:{INK};}}
QLabel#brandsub{{font-size:11px;color:{INK_2};}}
QWidget#nav{{background:{NAV};}}
QWidget#nav QLabel{{color:#8fa3b6;font-size:11px;padding:14px 16px 4px 16px;background:transparent;}}
QWidget#nav QPushButton{{color:#dbe6ef;background:transparent;border:0;border-left:3px solid transparent;
  text-align:left;padding:9px 14px;font-size:13px;border-radius:0;}}
QWidget#nav QPushButton:hover{{background:#243749;}}
QWidget#nav QPushButton:checked{{background:{NAV_ACTIVE};color:white;border-left:3px solid #6aabf1;font-weight:600;}}
QPushButton{{background:{SURFACE};border:1px solid #cfd8e1;border-radius:4px;padding:6px 12px;}}
QPushButton:hover{{background:#eef5fd;border-color:#9dc8f7;}}
QPushButton:disabled{{color:#a7b3bf;background:#f4f6f8;}}
QPushButton#primary{{background:{ACCENT};color:white;border-color:{ACCENT};font-weight:600;}}
QPushButton#primary:hover{{background:#2370cd;}}
QPushButton#ghost{{border:0;background:transparent;color:{ACCENT};padding:4px 6px;}}
QPushButton#ghost:hover{{text-decoration:underline;}}
QPushButton#chip{{border-radius:11px;padding:2px 10px;background:#eef5fd;border-color:#cce3fd;color:#1757ac;font-size:12px;}}
QComboBox,QDateEdit,QDateTimeEdit,QLineEdit,QSpinBox,QDoubleSpinBox{{background:{SURFACE};border:1px solid #cfd8e1;
  border-radius:4px;padding:4px 8px;min-height:22px;}}
QComboBox:focus,QDateEdit:focus,QLineEdit:focus,QSpinBox:focus{{border-color:{ACCENT};}}
QLabel#h1{{font-size:18px;font-weight:600;}}
QLabel#h2{{font-size:14px;font-weight:600;}}
QLabel#muted{{color:{INK_2};font-size:12px;}}
QLabel#notice{{color:#7a5300;background:{WARN_BG};padding:6px 10px;border-radius:4px;font-size:12px;}}
QLabel#cardvalue{{font-size:24px;font-weight:600;}}
QLabel#cardcap{{color:{INK_2};font-size:12px;}}
QFrame#card,QFrame#panel{{background:{SURFACE};border:1px solid {GRID};border-radius:6px;}}
QTableView{{background:{SURFACE};border:1px solid {GRID};gridline-color:#eef2f6;selection-background-color:#dcecfc;
  selection-color:{INK};alternate-background-color:#fafcfe;}}
QHeaderView::section{{background:#f4f7fa;color:{INK_2};border:0;border-bottom:1px solid {GRID};border-right:1px solid #eef2f6;
  padding:5px 6px;font-size:12px;}}
QTabWidget::pane{{border:1px solid {GRID};background:{SURFACE};}}
QTabBar::tab{{background:#eef2f6;padding:7px 14px;border:0;}}
QTabBar::tab:selected{{background:{SURFACE};color:{ACCENT};border-bottom:2px solid {ACCENT};}}
QTextBrowser,QListWidget,QTreeWidget,QGraphicsView{{background:{SURFACE};border:1px solid {GRID};border-radius:4px;}}
QSplitter::handle{{background:{PLANE};}}
QListWidget::item{{padding:5px 8px;}}
QListWidget::item:selected{{background:#dcecfc;color:{INK};}}
QToolTip{{background:white;color:{INK};border:1px solid #aec7da;padding:6px;}}
QStatusBar{{background:{SURFACE};border-top:1px solid {GRID};color:{INK_2};}}
QCheckBox{{spacing:6px;}}
QGroupBox{{border:1px solid {GRID};border-radius:6px;margin-top:14px;background:{SURFACE};}}
QGroupBox::title{{subcontrol-origin:margin;left:10px;padding:0 4px;color:{INK_2};}}
"""
