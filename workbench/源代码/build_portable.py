"""Run on Windows x64 with Python 3.12 and the pinned requirements installed."""

from pathlib import Path
import shutil
import PyInstaller.__main__

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
OUTPUT = ROOT.parent / "build-output"
WORK = ROOT.parent / "build-cache"
NAME = "通联资金分析工作台"


def build():
    PyInstaller.__main__.run(
        [
            "--noconfirm",
            "--onedir",
            "--windowed",
            "--name",
            NAME,
            "--distpath",
            str(OUTPUT),
            "--workpath",
            str(WORK),
            "--specpath",
            str(WORK),
            "--contents-directory",
            "_internal",
            "--paths",
            str(SOURCE),
            "--exclude-module",
            "numpy",
            "--exclude-module",
            "matplotlib",
            "--exclude-module",
            "tkinter",
            "--exclude-module",
            "PySide6.QtWebEngineCore",
            str(SOURCE / "launcher.py"),
        ]
    )
    destination = OUTPUT / NAME
    for name in [
        "demo_data.json",
        "chart_data.json",
        "导入模板.json",
        "使用说明.txt",
        "启动数据清洗.cmd",
        "启动数据可视化.cmd",
    ]:
        shutil.copy2(ROOT / name, destination / name)
    for name in ["源代码", "测试数据", "示例输出", "界面截图", "第三方许可"]:
        shutil.copytree(
            ROOT / name,
            destination / name,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    print("BUILT", destination)


if __name__ == "__main__":
    build()
