"""Resolve resources relative to this portable bundle, never to the current directory."""

import json, sys
from pathlib import Path, PurePosixPath

ROOT = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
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
