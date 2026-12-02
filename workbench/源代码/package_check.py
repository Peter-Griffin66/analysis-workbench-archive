"""Exercise the frozen app in isolation, including actual exports and provenance."""

from pathlib import Path
import sys, os, json, hashlib, tempfile, zipfile, csv, io, xml.etree.ElementTree as ET
from datetime import datetime
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QFontDatabase
from app_paths import ROOT, load_data
from demo_app import Main, STYLE
from cleaning_ui import CleaningWindow
from cleaning_export import export_bundle
from chart_ui import ChartWindow, STYLES
import openpyxl


def check():
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in ["msyh.ttc", "msyhbd.ttc"]:
        QFontDatabase.addApplicationFont(str(fonts / name))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    data = load_data("chart_data.json")
    assert len(data["records"]) == 4226 and len(data["files"]) == 13
    for file, digest in data["files"].items():
        source = Path(file)
        assert source.is_relative_to(ROOT)
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    w = Main()
    assert len(w.visible) == 6
    w.scenario(2)
    assert len(w.visible) == 4
    w.scenario(3)
    assert len(w.visible) == 5
    w.close()
    c = CleaningWindow(load_data("demo_data.json"))
    c.run_cleaning()
    assert c.result["summary"]["records"] == 17
    rendered = []
    with tempfile.TemporaryDirectory(prefix="workbench-check-") as tmp:
        tmp = Path(tmp)
        export_bundle(c.result, tmp / "clean.xlsx")
        export_bundle(c.result, tmp / "clean.zip", "csv")
        wb = openpyxl.load_workbook(tmp / "clean.xlsx")
        assert len(wb.sheetnames) == 5 and wb["清洗记录"].max_row == 18
        rows = {r[0].value: r for r in wb["清洗记录"].iter_rows(min_row=2)}
        assert rows["f1:1"][5].value == "6217001820109180000"
        assert rows["f1:1"][5].data_type == "s"
        assert rows["c1:1"][7].value == 103
        assert rows["c1:2"][7].value == 98
        wb.close()
        c.close()
        v = ChartWindow()
        v.resize(1680, 980)
        v.show()
        app.processEvents()
        for analysis, styles in STYLES.items():
            v.kind.setCurrentIndex(1 if analysis in ("flow", "scatter") else 0)
            v.change_analysis(analysis)
            for label, style in styles:
                v.style.setCurrentIndex(v.style.findData(style))
                app.processEvents()
                for fmt in ["png", "svg", "zip"]:
                    v.save_artifact(tmp / (style + "." + fmt), fmt)
                assert (tmp / (style + ".png")).stat().st_size > 2000
                ET.parse(tmp / (style + ".svg"))
                with zipfile.ZipFile(tmp / (style + ".zip")) as z:
                    detail = list(csv.reader(io.StringIO(z.read("来源明细.csv").decode("utf-8-sig"))))
                    assert len(detail) - 1 == len(v.rows)
                assert v.canvas.hits
                rendered.append(style)
        v.close()
    # new single-window workbench on a throw-away workspace
    from main_window import MainWindow
    from workspace import Workspace

    with tempfile.TemporaryDirectory(prefix="workbench-main-") as tmp:
        tmp = Path(tmp)
        ws = Workspace(tmp / "check.sqlite")
        assert len(ws.records) == 4226 and sum(len(e["records"]) == 2 for e in ws.events) > 200
        m = MainWindow(ws)
        m.snapshot_dir = lambda: tmp
        m.export_dir = lambda: tmp
        m.resize(1500, 900)
        m.show()
        pages = []
        for key in m.pages:
            m.go(key)
            app.processEvents()
            pages.append(key)
        m.go("trace", start="c:现金存入:沈海辰")
        assert any("朱离" in p["chain"] for p in m.pages["trace"].result["paths"])
        html_report = m.export_report(tmp / "report.html", open_after=False)
        assert html_report.stat().st_size > 10000
        m.close()
        ws.store.close()
    report = {
        "status": "PASS",
        "bundle_root": str(ROOT),
        "working_directory": str(Path.cwd()),
        "frozen": bool(getattr(sys, "frozen", False)),
        "source_files": 13,
        "source_rows": 4226,
        "cleaning_rows": 17,
        "xlsx_sheets": 5,
        "charts": rendered,
        "export_formats": ["XLSX", "CSV ZIP", "PNG", "SVG"],
        "source_hashes": "13/13 unchanged",
        "workbench_pages": pages,
    }
    (ROOT / "打包运行验证.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0
