"""Build and verify the Windows portable package (run on Windows x64, Python 3.12).

1. Run the regression tests.
2. Build with PyInstaller (build_portable.py).
3. Copy the build to a folder whose path contains Chinese characters and spaces, then run
   ``通联资金分析工作台.exe --package-check`` from C:\\Windows with Python/Qt variables removed and
   PATH limited to System32, as a clean machine would.
4. Write 打包运行验证.json and 文件校验清单.json into the package and zip it as
   workbench-windows-x64.zip (top folder 通联资金分析工作台), next to this source folder.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
NAME = "通联资金分析工作台"
ZIP = ROOT / "workbench-windows-x64.zip"


def run_tests():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    code = (
        "import unittest,sys,json;"
        "r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('.', pattern='test_*.py'));"
        "print('TESTS_RUN', r.testsRun);"
        "sys.exit(0 if r.wasSuccessful() else 1)"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=SOURCE, env=env, capture_output=True, text=True, encoding="utf-8")
    print(out.stdout[-3000:], out.stderr[-6000:])
    if out.returncode:
        raise SystemExit("regression tests failed")
    return int(next(line.split()[1] for line in out.stdout.splitlines() if line.startswith("TESTS_RUN")))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_env():
    keep = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "QT_", "PYSIDE", "VIRTUAL_ENV", "CONDA"))}
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    keep["PATH"] = str(system32)
    return keep


def portable_check(build):
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "带空格 测试" / NAME
        shutil.copytree(build, target)
        exe = target / f"{NAME}.exe"
        windir = os.environ.get("SystemRoot", r"C:\Windows")
        result = subprocess.run([str(exe), "--package-check"], cwd=windir, env=clean_env(), timeout=900)
        report_path = target / "打包运行验证.json"
        if result.returncode or not report_path.exists():
            log = target / "启动错误.log"
            print(log.read_text(encoding="utf-8") if log.exists() else "no 启动错误.log")
            raise SystemExit(f"package check failed (exit code {result.returncode})")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") != "PASS" or not report.get("frozen"):
            raise SystemExit(f"package check did not pass: {report}")
        return report


def checksum_list(folder):
    files = []
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.name != "文件校验清单.json":
            files.append(dict(file=p.relative_to(folder).as_posix(), bytes=p.stat().st_size, sha256=sha256(p)))
    return files


def main():
    if os.name != "nt":
        raise SystemExit("Run this on Windows x64: PyInstaller builds for the platform it runs on.")
    tests = run_tests()
    import build_portable

    build_portable.build()
    build = build_portable.OUTPUT / NAME
    report = portable_check(build)
    report.update(
        bundle_root="（构建机临时目录，见 portable_test）",
        working_directory=os.environ.get("SystemRoot", r"C:\Windows"),
        regression_tests_passed=tests,
        portable_test="Copied to a folder containing Chinese and spaces; launched from Windows directory with Python/Qt environment overrides removed and PATH restricted to System32.",
        built_with=f"Python {sys.version.split()[0]} · PyInstaller {__import__('PyInstaller').__version__}",
        source_commit=os.environ.get("GITHUB_SHA", ""),
    )
    (build / "打包运行验证.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (build / "文件校验清单.json").write_text(json.dumps(checksum_list(build), ensure_ascii=False, indent=1), encoding="utf-8")
    if ZIP.exists():
        ZIP.unlink()
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(build.rglob("*")):
            if p.is_file():
                z.write(p, f"{NAME}/{p.relative_to(build).as_posix()}")
    print("PACKAGE", ZIP, ZIP.stat().st_size, sha256(ZIP))
    print("TESTS", tests, "CHECK", report["status"], report["source_hashes"], len(report.get("workbench_pages", [])), "pages")


if __name__ == "__main__":
    main()
