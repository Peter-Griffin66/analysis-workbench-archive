"""Resolve resources relative to this portable bundle, never to the current directory."""

import json, os, sys
from pathlib import Path, PurePosixPath

ROOT = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)


def _is_writable(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-test"
        probe.write_bytes(b"")
        probe.unlink()
        return True
    except OSError:
        return False


def user_data_root():
    """Per-user folder used when the program folder is read-only (Program Files, network share…)."""
    base = (
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("XDG_DATA_HOME")
        or str(Path.home() / ".local" / "share")
    )
    return Path(base) / "通联资金分析工作台"


def writable_dir(name):
    """<bundle>/<name> if it can be written, otherwise the same folder under the user's data folder."""
    for root in (ROOT, user_data_root()):
        folder = root / name
        if _is_writable(folder):
            return folder
    raise PermissionError(
        f"无法写入“{ROOT / name}”或“{user_data_root() / name}”，请把程序解压到可写入的文件夹。"
    )


def source_path(value):
    parts = PurePosixPath(str(value).replace("\\", "/")).parts
    if len(parts) >= 2 and parts[-2] in ("话单数据", "账单数据"):
        return str(ROOT / "测试数据" / parts[-2] / parts[-1])
    return str(value)


def load_data(name):
    if name not in ("demo_data.json", "chart_data.json"):
        raise ValueError("不支持的数据文件")
    data = json.loads((ROOT / name).read_text(encoding="utf-8"))

    def resolve(node):
        if isinstance(node, list):
            for item in node:
                resolve(item)
        elif isinstance(node, dict):
            if isinstance(node.get("path"), str):
                node["path"] = source_path(node["path"])
            if isinstance(node.get("files"), dict):
                node["files"] = {source_path(k): v for k, v in node["files"].items()}
            for value in node.values():
                resolve(value)

    resolve(data)
    return data
