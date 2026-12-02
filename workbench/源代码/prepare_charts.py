from app_paths import ROOT as APP_ROOT

"""Read all sample source rows; never modify or deduplicate source workbooks."""
from pathlib import Path
import json, re, hashlib
from datetime import datetime, date
from collections import Counter
import openpyxl
from openpyxl.utils import get_column_letter
from cleaning_model import clean_batch

HERE = APP_ROOT
ROOT = APP_ROOT / "测试数据"


def prepare(root=ROOT):
    groups = []
    files = {}
    owners = {}
    originals = {}
    for fi, path in enumerate(sorted(root.rglob("*.xlsx"))):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        files[str(path)] = digest
        owner = re.split(r"[（(]", path.stem)[0]
        kind = "calls" if path.parent.name == "话单数据" else "funds"
        wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
        for ws in wb:
            it = ws.iter_rows()
            headers = [str(c.value).strip() if c.value is not None else "" for c in next(it, [])]
            for rn, cells in enumerate(it, 2):
                if not any(c.value is not None and str(c.value).strip() for c in cells):
                    continue
                raw = {
                    h: {
                        "value": (
                            c.value.isoformat(" ")
                            if isinstance(c.value, datetime)
                            else c.value.isoformat() if isinstance(c.value, date) else c.value
                        ),
                        "cell": f"{get_column_letter(ci)}{rn}",
                        "type": c.data_type,
                    }
                    for ci, (h, c) in enumerate(zip(headers, cells), 1)
                    if h
                }
                gid = f"{fi}-{ws.title}-{rn}"
                owners[gid] = owner
                originals[gid] = raw
                groups.append(
                    dict(
                        id=gid,
                        kind=kind,
                        sources=[
                            dict(
                                file=path.name, path=str(path), sha256=digest, sheet=ws.title, row=rn, raw=raw
                            )
                        ],
                    )
                )
        wb.close()
    cleaned = clean_batch({"groups": groups, "files": files})
    records = []
    for r in cleaned["records"]:
        raw = originals[r["group_id"]]

        def val(*keys):
            return next(
                (str(raw[k]["value"]).strip() for k in keys if k in raw and raw[k]["value"] is not None), ""
            )

        records.append(
            {
                k: r[k]
                for k in (
                    "id",
                    "kind",
                    "file",
                    "path",
                    "sha256",
                    "sheet",
                    "row",
                    "time",
                    "duration",
                    "amount",
                    "currency",
                    "issues",
                )
            }
            | dict(
                owner=owners[r["group_id"]],
                owner_id=val("用户号码", "本人号码", "本人卡号"),
                peer_id=val("对方号码", "对方卡号"),
                peer_name=val("对方机主信息", "对方户主信息"),
                direction={"主叫": "out", "被叫": "in", "转入": "in", "转出": "out"}.get(
                    r["direction"], "unknown"
                ),
                raw_direction=r["direction"],
                raw=raw,
            )
        )
    result = dict(
        created_at=cleaned["created_at"],
        files=files,
        records=records,
        summary=dict(
            rows=len(records),
            files=len(files),
            kinds=dict(Counter(r["kind"] for r in records)),
            issues=dict(Counter(x for r in records for x in r["issues"])),
            unparsed_time=sum(not r["time"] for r in records),
        ),
        rule="来源记录统计，未合并镜像记录；人物按源文件标签归组；金额按币种且排除负值及无效格式；方向只接受显式主被叫/转入转出。",
    )
    (HERE / "chart_data.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(prepare()["summary"], ensure_ascii=False))
