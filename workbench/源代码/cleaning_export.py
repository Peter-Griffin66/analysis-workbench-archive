"""Full-batch exports with an explicit scope and source-level audit trail."""

import csv, io, json, os, tempfile, zipfile
from pathlib import Path

from portable_xlsx import write_workbook


def build_tables(result):
    def tab(name, headers, rows, widths):
        return dict(name=name, headers=headers, rows=rows, widths=widths)

    records = []
    for r in result["records"]:
        amount = (
            float(r["amount"])
            if r["amount"] is not None and len(r["amount"].replace(".", "").replace("-", "")) <= 15
            else r["amount"]
        )
        records.append(
            [
                r["id"],
                "通信" if r["kind"] == "calls" else "资金",
                r["time"],
                r["from_name"],
                r["to_name"],
                r["from_id"],
                r["to_id"],
                r["duration"],
                amount,
                r["currency"],
                r["status"],
                "；".join(r["issues"]),
                r["file"],
                r["sheet"],
                r["row"],
                r["group_id"],
            ]
        )
    summary = result["summary"]
    notes = [
        ["清洗版本", result["version"]],
        ["导出范围", f"完整样本批次：{summary['records']} 条来源记录；不受页面问题筛选影响"],
        ["执行时间", result["created_at"]],
        ["统计口径", "一行一来源；候选双边记录未合并，禁止直接加总为独立事件金额"],
        ["人员归属", "按来源户名展示，身份归属未确认"],
        ["时间口径", "保留来源日期与时刻，未做时区转换；日期与中文星期冲突单列"],
        ["缺失与冲突", "保留空币种、双时间、双时长；未推测缺失值"],
        ["标识保护", "XLSX 标识为文本；CSV 长数字/前导零/公式危险前缀加单引号作为文本保护"],
        ["源文件策略", "使用缓存的原始字段；原始工作簿只读"],
        ["规范化来源行", summary["changed_records"]],
        ["待核对来源行", summary["issue_records"]],
        ["格式转换项", summary["changes"]],
        ["问题项（可重叠）", summary["issues"]],
    ]
    return [
        tab(
            "清洗记录",
            [
                "来源记录ID",
                "类型",
                "标准时间",
                "发起方户名",
                "接收方户名",
                "发起标识",
                "接收标识",
                "时长(秒)",
                "金额",
                "币种",
                "处理状态",
                "待核对事项",
                "来源文件",
                "工作表",
                "源行号",
                "候选组（未合并）",
            ],
            records,
            [15, 9, 25, 16, 16, 26, 26, 13, 18, 10, 15, 44, 31, 12, 10, 21],
        ),
        tab(
            "待核对问题",
            ["来源记录ID", "问题类型", "字段", "说明", "来源文件", "工作表", "源行号", "单元格"],
            [
                [i[k] for k in ["record_id", "issue", "field", "detail", "file", "sheet", "row", "cell"]]
                for i in result["issues"]
            ],
            [15, 23, 20, 95, 31, 12, 10, 12],
        ),
        tab(
            "处理日志",
            ["来源记录ID", "字段", "清洗前", "清洗后", "转换规则", "来源文件", "工作表", "源行号", "单元格"],
            [
                [
                    i[k]
                    for k in ["record_id", "field", "before", "after", "rule", "file", "sheet", "row", "cell"]
                ]
                for i in result["changes"]
            ],
            [15, 21, 38, 28, 76, 31, 12, 10, 12],
        ),
        tab(
            "原始字段",
            [
                "来源记录ID",
                "字段",
                "原始值",
                "单元格",
                "原始类型",
                "来源文件",
                "工作表",
                "源行号",
                "来源路径",
                "SHA256",
            ],
            [
                [
                    str(i[k]) if k == "value" and i[k] is not None else i[k]
                    for k in [
                        "record_id",
                        "field",
                        "value",
                        "cell",
                        "type",
                        "file",
                        "sheet",
                        "row",
                        "path",
                        "sha256",
                    ]
                ]
                for i in result["raw_fields"]
            ],
            [15, 24, 51, 12, 13, 31, 12, 10, 105, 70],
        ),
        tab("导出说明", ["项目", "内容"], notes, [25, 115]),
    ]


def csv_value(value):
    if value is None:
        return ""
    s = str(value)
    if s[:1] in ("=", "+", "-", "@", "\t", "\r", "\n") or (
        s.isdigit() and (len(s) > 10 or s.startswith("0"))
    ):
        return "'" + s
    return s


def export_bundle(result, target, format="xlsx", preview_dir=None):
    target = Path(target)
    if format not in ("xlsx", "csv"):
        raise ValueError("不支持的导出格式")
    if target.suffix.lower() != (".xlsx" if format == "xlsx" else ".zip"):
        raise ValueError("文件扩展名与导出格式不一致")
    if target.exists():
        raise FileExistsError("文件已存在，请选择新名称；原文件未覆盖。")
    target.parent.mkdir(parents=True, exist_ok=True)
    tables = build_tables(result)
    with tempfile.TemporaryDirectory(prefix=".clean-export-", dir=target.parent) as tmp:
        temporary = Path(tmp) / target.name
        if format == "csv":
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as z:
                for table in tables:
                    buffer = io.StringIO(newline="")
                    writer = csv.writer(buffer)
                    writer.writerow(table["headers"])
                    writer.writerows([[csv_value(v) for v in row] for row in table["rows"]])
                    z.writestr(table["name"] + ".csv", buffer.getvalue().encode("utf-8-sig"))
        else:
            write_workbook(tables, temporary)
        if not temporary.exists() or temporary.stat().st_size == 0:
            raise RuntimeError("导出未生成有效文件")
        # Windows rename refuses an existing destination, including a concurrent write.
        if target.exists():
            raise FileExistsError("目标文件已存在，未覆盖。")
        os.rename(temporary, target)
    return {
        "path": str(target),
        "bytes": target.stat().st_size,
        "records": len(result["records"]),
        "sheets": len(tables),
        "format": format,
    }
