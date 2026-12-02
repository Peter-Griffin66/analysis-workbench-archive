from app_paths import ROOT as APP_ROOT
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import re, json, hashlib
import openpyxl

ROOT = APP_ROOT / "测试数据"
OUT = APP_ROOT
CASES = [
    ("c1", "calls", [("话单数据/沈海辰(AA).xlsx", "Sheet1", 2), ("话单数据/赵南星(AAA).xlsx", "Sheet1", 9)]),
    (
        "c2",
        "calls",
        [("话单数据/沈海辰(AA).xlsx", "Sheet1", 127), ("话单数据/赵南星(AAA).xlsx", "Sheet1", 12)],
    ),
    (
        "c3",
        "calls",
        [("话单数据/沈海辰(AA).xlsx", "Sheet1", 128), ("话单数据/李三才(AAA2).xlsx", "Sheet1", 3)],
    ),
    (
        "c4",
        "calls",
        [("话单数据/沈海辰(AA).xlsx", "Sheet1", 129), ("话单数据/周兰（AAA1）.xlsx", "Sheet1", 3)],
    ),
    ("f0", "funds", [("账单数据/沈海辰（AA）.xlsx", "Sheet1", 5)]),
    ("f1", "funds", [("账单数据/沈海辰（AA）.xlsx", "Sheet1", 6), ("账单数据/杨晴（A）.xlsx", "Sheet1", 12)]),
    ("f2", "funds", [("账单数据/杨晴（A）.xlsx", "Sheet1", 13), ("账单数据/施璐(B).xlsx", "Sheet1", 12)]),
    ("f3", "funds", [("账单数据/施璐(B).xlsx", "Sheet1", 13), ("账单数据/杨木木（BB）.xlsx", "Sheet1", 5)]),
    ("f4", "funds", [("账单数据/朱离(BB1).xlsx", "Sheet1", 6), ("账单数据/杨木木（BB）.xlsx", "Sheet1", 6)]),
]
files = {}
groups = []
for gid, kind, refs in CASES:
    rows = []
    for rel, sheet, rn in refs:
        p = ROOT / rel
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        files[str(p)] = sha
        w = openpyxl.load_workbook(p, read_only=True, data_only=False)
        ws = w[sheet]
        headers = [c.value for c in next(ws.iter_rows(max_row=1))]
        cells = next(ws.iter_rows(min_row=rn, max_row=rn))
        raw = {
            h: {
                "value": c.value.isoformat(" ") if isinstance(c.value, datetime) else c.value,
                "cell": f"{openpyxl.utils.get_column_letter(i)}{rn}",
                "type": c.data_type,
            }
            for i, (h, c) in enumerate(zip(headers, cells), 1)
        }
        w.close()

        def v(*names):
            return next((raw[n]["value"] for n in names if n in raw and raw[n]["value"] is not None), "")

        own = str(v("用户号码", "本人号码", "本人卡号")).strip()
        peer = str(v("对方号码", "对方卡号")).strip()
        on = str(v("用户机主信息", "本人户主信息", "本人户名")).strip()
        pn = str(v("对方机主信息", "对方户主信息")).strip()
        when = str(v("通话时间", "交易时间")).strip()
        mt = re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", when)
        assert mt, when
        when = mt[0]
        direction = v("呼叫类型", "存取类型")
        inc = direction in ("被叫", "转入")
        assert direction in ("主叫", "被叫", "转入", "转出")
        src, dst = (peer, own) if inc else (own, peer)
        sn, dn = (pn, on) if inc else (on, pn)
        if not src:
            src = "cash:" + gid
            sn = "ATM存入事件"
        if not dn:
            dn = "沈海辰" if dst == "6217001820109180000" else "未记载户名"
        amount = str(Decimal(str(v("交易金额")).replace(",", ""))) if kind == "funds" else None
        ds = str(v("通话时长", "时长"))
        dur = (
            sum(
                int(n) * {"小时": 3600, "分": 60, "秒": 1}[unit]
                for n, unit in re.findall(r"(\d+)(小时|分|秒)", ds)
            )
            if kind == "calls"
            else None
        )
        if kind == "calls" and re.fullmatch(r"\d+", ds):
            dur = int(ds)
        rows.append(
            {
                "file": p.name,
                "path": str(p),
                "sha256": sha,
                "sheet": sheet,
                "row": rn,
                "raw": raw,
                "time": when,
                "from_id": src,
                "to_id": dst,
                "from_name": sn,
                "to_name": dn,
                "direction": direction,
                "amount": amount,
                "currency": str(v("币种")) if kind == "funds" else "",
                "duration": dur,
            }
        )
    first = rows[0]
    assert all((r["from_id"], r["to_id"]) == (first["from_id"], first["to_id"]) for r in rows), gid
    problems = []
    if len(set(r["time"] for r in rows)) > 1:
        problems.append("双方时间不同")
    if kind == "calls" and len(set(r["duration"] for r in rows)) > 1:
        problems.append("时长冲突")
    if kind == "funds" and any(not r["currency"] for r in rows):
        problems.append("币种缺失")
    groups.append(
        {
            "id": gid,
            "kind": kind,
            "from": first["from_name"],
            "to": first["to_name"],
            "from_id": first["from_id"],
            "to_id": first["to_id"],
            "time": min(r["time"] for r in rows),
            "end_time": max(r["time"] for r in rows),
            "amount": first["amount"],
            "currency": first["currency"],
            "duration": first["duration"],
            "issues": problems,
            "status": (
                " / ".join(problems)
                if problems
                else ("对手未知 · 单边记录" if gid == "f0" else "双边一致 · 匹配预览")
            ),
            "sources": rows,
        }
    )
for path, sha in files.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == sha
body = {
    "title": "美亚样本片段演示",
    "note": "17 条原始记录，9 组匹配预览；按来源户名展示，归属与同笔匹配未正式审批。仅演示所选片段，未全量导入。",
    "files": files,
    "groups": groups,
}
(OUT / "demo_data.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
print(
    json.dumps(
        {
            "groups": len(groups),
            "source_rows": sum(len(g["sources"]) for g in groups),
            "source_files": len(files),
            "issues": {g["id"]: g["issues"] for g in groups if g["issues"]},
        },
        ensure_ascii=False,
    )
)
