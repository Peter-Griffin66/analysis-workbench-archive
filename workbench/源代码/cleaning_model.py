"""Read-only field normalization. One output row per source row, never a merge."""

import copy, re
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation

VERSION = "样本清洗 v1.0"


def display(value):
    return "" if value is None else str(value)


def clean_batch(data):
    records = []
    changes = []
    issues = []
    raw_fields = []

    def problem(r, issue, field, detail, cell=""):
        issues.append(
            dict(
                record_id=r["id"],
                group_id=r["group_id"],
                file=r["file"],
                sheet=r["sheet"],
                row=r["row"],
                cell=cell,
                issue=issue,
                field=field,
                detail=detail,
            )
        )
        if issue not in r["issues"]:
            r["issues"].append(issue)

    for group in data["groups"]:
        group_rows = []
        for index, src in enumerate(group["sources"], 1):
            raw = src["raw"]
            r = {k: src[k] for k in ("file", "path", "sha256", "sheet", "row")}
            r.update(
                id=f"{group['id']}:{index}",
                group_id=group["id"],
                kind=group["kind"],
                issues=[],
                raw=copy.deepcopy(raw),
                time="",
                duration=None,
                amount=None,
                currency="",
            )

            def field(*names):
                name = next((n for n in names if n in raw), names[0])
                return name, raw.get(name, {"value": None, "cell": "", "type": ""})

            def conversion(name, cell, new, rule):
                if display(cell["value"]) != display(new):
                    changes.append(
                        dict(
                            record_id=r["id"],
                            file=r["file"],
                            sheet=r["sheet"],
                            row=r["row"],
                            cell=cell["cell"],
                            field=name,
                            before=display(cell["value"]),
                            after=display(new),
                            rule=rule,
                        )
                    )

            for name, cell in raw.items():
                raw_fields.append(
                    dict(
                        record_id=r["id"],
                        file=r["file"],
                        path=r["path"],
                        sheet=r["sheet"],
                        row=r["row"],
                        field=name,
                        value=cell["value"],
                        cell=cell["cell"],
                        type=cell["type"],
                        sha256=r["sha256"],
                    )
                )
            name, cell = field("通话时间", "交易时间")
            text = display(cell["value"]).strip()
            mt = re.fullmatch(
                r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})[ T](\d{1,2}):(\d{2}):(\d{2})(?:\s+(?:星期|周)([一二三四五六日天]))?",
                text,
            )
            try:
                if not mt or cell["type"] == "f":
                    raise ValueError()
                dt = datetime(*map(int, mt.groups()[:6]))
                r["time"] = dt.strftime("%Y-%m-%d %H:%M:%S")
                conversion(name, cell, r["time"], "统一年月日时分秒；不改动日期与时刻")
                if mt[7] and ("一二三四五六日".index(mt[7].replace("天", "日")) != dt.weekday()):
                    problem(
                        r,
                        "星期不一致",
                        name,
                        f"原文星期{mt[7]}；日期对应星期{'一二三四五六日'[dt.weekday()]}。保留日期并待核对。",
                        cell["cell"],
                    )
            except (ValueError, OverflowError):
                problem(r, "时间无法解析", name, "保留原值，标准时间留空。", cell["cell"])
            identifiers = []
            for names in [("用户号码", "本人号码", "本人卡号"), ("对方号码", "对方卡号")]:
                name, cell = field(*names)
                v = display(cell["value"]).strip()
                identifiers.append(v)
                conversion(name, cell, v, "仅去除标识首尾空格，保持文本及前导零")
                if cell["type"] == "n" and len(re.sub(r"\D", "", v)) > 15:
                    problem(
                        r,
                        "长标识精度风险",
                        name,
                        "来源为数字单元格且超过 15 位；保留读取值，需原始文本复核，不能恢复丢失位数。",
                        cell["cell"],
                    )
                elif re.search(r"\d[eE][+-]?\d", v):
                    problem(r, "科学计数标识待核", name, "保留原表示，不推测完整号码。", cell["cell"])
                if not v:
                    problem(
                        r, "对手或本人标识缺失", name, "标准标识保持空值，不生成共同未知对象。", cell["cell"]
                    )
            direction = display(field("呼叫类型", "存取类型")[1]["value"]).strip()
            r["direction"] = direction
            own_name = display(field("用户机主信息", "本人户主信息", "本人户名")[1]["value"]).strip()
            peer_name = display(field("对方机主信息", "对方户主信息")[1]["value"]).strip()
            if direction in ("被叫", "转入"):
                r["from_id"], r["to_id"] = identifiers[::-1]
                r["from_name"], r["to_name"] = peer_name, own_name
            elif direction in ("主叫", "转出"):
                r["from_id"], r["to_id"] = identifiers
                r["from_name"], r["to_name"] = own_name, peer_name
            else:
                r.update(from_id="", to_id="", from_name="", to_name="")
                problem(r, "方向无法识别", "方向", "不推测发起方或接收方。")
            if group["kind"] == "calls":
                name, cell = field("通话时长", "时长")
                text = display(cell["value"]).strip()
                mt = re.fullmatch(r"(?:(\d+)小时)?(?:(\d+)分)?(?:(\d+)秒)?", text)
                if cell["type"] != "f" and re.fullmatch(r"\d+", text):
                    r["duration"] = int(text)
                elif cell["type"] != "f" and mt and any(v is not None for v in mt.groups()):
                    r["duration"] = sum(int(v or 0) * unit for v, unit in zip(mt.groups(), [3600, 60, 1]))
                else:
                    problem(r, "时长无法解析", name, "保留原值；时长秒数留空，不按零秒处理。", cell["cell"])
                if r["duration"] is not None:
                    conversion(name, cell, r["duration"], "中文小时/分/秒换算为整数秒")
            else:
                name, cell = field("交易金额")
                text = display(cell["value"]).strip()
                try:
                    if cell["type"] == "f" or not re.fullmatch(
                        r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?", text
                    ):
                        raise InvalidOperation()
                    amount = Decimal(text.replace(",", ""))
                    r["amount"] = format(amount, ".2f")
                    conversion(name, cell, r["amount"], "校验千分位后移除分隔符，保留两位小数；不更改金额")
                    if amount < 0:
                        problem(r, "负金额待核", name, "保留原始符号；未反转交易方向。", cell["cell"])
                except InvalidOperation:
                    problem(
                        r,
                        "金额无法规范化",
                        name,
                        "分隔符或小数位不符合规则；保留原值，标准金额留空。",
                        cell["cell"],
                    )
                name, cell = field("币种")
                r["currency"] = display(cell["value"]).strip()
                if not r["currency"]:
                    problem(r, "币种缺失", name, "保持空值，不从另一侧账单自动补填 CNY。", cell["cell"])
            group_rows.append(r)
            records.append(r)
        if len(group_rows) > 1:
            checks = (
                [("time", "双方时间不同", "时间"), ("duration", "时长冲突", "时长(秒)")]
                if group["kind"] == "calls"
                else [
                    ("time", "双方时间不同", "时间"),
                    ("amount", "金额冲突", "金额"),
                    ("currency", "币种不一致", "币种"),
                ]
            )
            for key, issue, field_name in checks:
                vals = {r[key] for r in group_rows if r[key] not in ("", None)}
                if len(vals) > 1:
                    detail = (
                        "候选组 "
                        + group["id"]
                        + " 的来源值："
                        + " / ".join(str(v) for v in sorted(vals))
                        + "；全部保留，未合并。"
                    )
                    for r in group_rows:
                        problem(r, issue, field_name, detail)
            if len({(r["from_id"], r["to_id"]) for r in group_rows}) > 1:
                for r in group_rows:
                    problem(r, "匹配标识不同", "标识", "候选组中的标识不一致；需复核，不执行合并。")
    changed = {c["record_id"] for c in changes}
    for r in records:
        r["status"] = "待核对" if r["issues"] else "已规范化" if r["id"] in changed else "无格式变化"
    return {
        "version": VERSION,
        "created_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "records": records,
        "changes": changes,
        "issues": issues,
        "raw_fields": raw_fields,
        "files": dict(data["files"]),
        "summary": {
            "records": len(records),
            "changed_records": len(changed),
            "issue_records": sum(bool(r["issues"]) for r in records),
            "changes": len(changes),
            "issues": len(issues),
            "groups": len(data["groups"]),
        },
    }
