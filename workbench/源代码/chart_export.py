"""Export chart aggregates, selected source rows and explicit scope together."""

import csv, io, json, re, zipfile
from pathlib import Path
from datetime import datetime


def safe(value):
    s = "" if value is None else str(value)
    return (
        "'" + s
        if (
            s.lstrip().startswith(("=", "+", "-", "@"))
            or re.fullmatch(r"\d{12,}", s)
            or re.fullmatch(r"0\d+", s)
        )
        else s
    )


def csv_bytes(headers, rows):
    f = io.StringIO(newline="")
    w = csv.writer(f)
    w.writerow(headers)
    w.writerows([[safe(v) for v in r] for r in rows])
    return f.getvalue().encode("utf-8-sig")


def export_data(view, rows, scope, target):
    target = Path(target)
    if target.exists():
        raise FileExistsError("该文件已存在，请更换名称")
    target.parent.mkdir(parents=True, exist_ok=True)
    metadata = dict(
        exported_at=datetime.now().astimezone().isoformat(),
        scope=scope,
        unit=view["unit"],
        metric=view["metric"],
        analysis=view["analysis"],
        excluded_from_chart=view["excluded"],
        detail_rows=len(rows),
        rule="按来源行统计，未自动合并镜像；金额不跨币种合计；数字型长标识保留读值并需复核；人物按文件标签。CSV 中长标识和公式前缀加单引号保护。统计表包括当前整张图，明细表按当前图形选择导出。净流向只描述当前账单的净额，不表示资金因果路径。",
        source_hashes={r["path"]: r["sha256"] for r in rows},
    )
    stat = []
    for b in view["items"]:
        stat.append([b["label"], *b["values"], len(b["ids"])])
    detail = [
        [
            r[k]
            for k in (
                "id",
                "owner",
                "kind",
                "time",
                "direction",
                "peer_name",
                "peer_id",
                "duration",
                "amount",
                "currency",
                "file",
                "sheet",
                "row",
            )
        ]
        + ["；".join(r["issues"]), r["path"], r["sha256"]]
        for r in rows
    ]
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "图表统计.csv",
            csv_bytes(
                ["分组", *[s["name"] + "（" + view["unit"] + "）" for s in view["legend"]], "来源行数"], stat
            ),
        )
        z.writestr(
            "来源明细.csv",
            csv_bytes(
                [
                    "记录ID",
                    "人物文件标签",
                    "数据类型",
                    "时间",
                    "方向",
                    "对手名称",
                    "对手标识",
                    "时长秒",
                    "金额",
                    "币种",
                    "文件",
                    "工作表",
                    "源行",
                    "核对提示",
                    "路径",
                    "SHA256",
                ],
                detail,
            ),
        )
        if view["analysis"] == "flow":
            z.writestr(
                "净流向.csv",
                csv_bytes(
                    ["相对当前人物方向", "对手", "净额（元）", "来源行数"],
                    [
                        [s, i["label"], i["value"], len(i["ids"])]
                        for s, key in [("净流入", "incoming"), ("净流出", "outgoing")]
                        for i in view[key]
                    ],
                ),
            )
        z.writestr("筛选与统计口径.json", json.dumps(metadata, ensure_ascii=False, indent=2))
    return target
