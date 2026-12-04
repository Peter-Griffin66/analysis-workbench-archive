"""Plain-language wording and automatically generated leads (重点线索) for the start screen and sidebars.

Leads are hints for an analyst to check, never conclusions. Every lead keeps the event ids it came from.
"""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

import analysis as A

# ---------------------------------------------------------------- plain wording

ISSUE_PLAIN = {
    "对手或本人标识缺失": "没有对方账户/号码",
    "长标识精度风险": "卡号不完整（Excel 截断）",
    "方向无法识别": "收付方向不明",
    "星期不一致": "星期与日期不符",
    "金额无法规范化": "金额格式异常",
    "负金额待核": "金额为负数",
    "时间无法解析": "缺少时间",
    "币种缺失": "未写币种",
    "时长无法解析": "通话时长格式异常",
    "双边差异": "两份记录不一致",
    "身份候选匹配": "卡号不完整，归属待确认",
}
ROUTINE_NO_PEER = {"现金存入", "现金支取", "费用利息", "消费"}
KIND_WORD = {"现金存入": "存现", "现金支取": "取现", "费用利息": "费用", "消费": "消费"}


def duration_text(seconds):
    if seconds is None:
        return "时长不明"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return (f"{h} 小时 " if h else "") + (f"{m} 分 " if m or h else "") + f"{s} 秒"


def yuan(amount):
    return "金额不明" if amount in (None, "") else f"{Decimal(amount):,.2f} 元"


def wan(amount):
    v = Decimal(amount or 0)
    if v >= 100000000:
        return f"{v / 100000000:,.2f} 亿元"
    if v >= 10000:
        return f"{v / 10000:,.2f}".rstrip("0").rstrip(".") + " 万元"
    return f"{v:,.2f} 元"


def kind_word(e):
    if e["kind"] == "calls":
        return "通话"
    return KIND_WORD.get(e.get("category"), "转账")


def value_text(e):
    return duration_text(e["duration"]) if e["kind"] == "calls" else yuan(e["amount"])


def record_hints(r):
    out = []
    for issue in r["issues"]:
        if issue == "对手或本人标识缺失" and r.get("category") in ROUTINE_NO_PEER:
            continue  # cash, fees… have no counterparty by nature
        out.append(ISSUE_PLAIN.get(issue, issue))
    return out


def event_hints(ws, e):
    """Only what needs attention, in plain words. Empty for routine rows."""
    hints = []
    if e["status"] == "双边存在差异":
        hints.append(
            "两份记录不一致：" + "；".join(n.replace("两侧", "") for n in e["notes"] if n.startswith("两侧"))
        )
    elif e["status"].startswith("单边记录（"):
        hints.append("对方的记录里没有这一笔")
    if "身份候选匹配" in e["issues"]:
        who = ws.label(e["dst"] if e["dst"].startswith("p:") else e["src"])
        hints.append(f"卡号不完整，可能是 {who}")
    currency_noted = any("币种" in h for h in hints)
    for r in ws.records_of(e):
        for h in record_hints(r):
            if (
                h in hints
                or h in ("两份记录不一致", "卡号不完整，归属待确认")
                or (h == "未写币种" and currency_noted)
            ):
                continue
            hints.append(h)
    return hints


def status_plain(e):
    if e["status"] == "双边一致":
        return "双方记录一致"
    if e["status"] == "双边存在差异":
        return "双方都有记录，但内容不一致"
    if e["status"].startswith("单边记录（"):
        return "只有一方的记录（对方的记录里没有这一笔）"
    return "只有一方的记录"


# ---------------------------------------------------------------- leads


def ts(t):
    return datetime.strptime(t, "%Y-%m-%d %H:%M:%S")


def _gap(a, b):
    minutes = int((ts(b) - ts(a)).total_seconds() // 60)
    return f"{minutes} 分钟" if minutes < 120 else f"{minutes // 60} 小时"


def cash_chains(ws, min_amount=100000):
    out = []
    for e in ws.events:
        if e["src"].startswith("c:现金存入") and e["amount"] and Decimal(e["amount"]) >= min_amount:
            tr = A.trace(ws, e["src"], "down", max_hops=8, window_hours=24, min_amount=min_amount)
            paths = [p for p in tr["paths"] if p["path"][0] == e["id"]]
            if not paths:
                continue
            best = max(paths, key=lambda p: p["hops"])
            names = best["chain"].split(" → ")
            out.append(
                dict(
                    kind="cash",
                    tag="大额现金流转",
                    score=(0, -Decimal(e["amount"])),
                    time=e["time"],
                    people=[n for n in names if n in ws.entities.persons],
                    title=f"{ws.label(e['dst'])} 存入现金 {wan(e['amount'])}，24 小时内经 {best['hops'] - 1} 个账户转到 {names[-1]}",
                    detail="路径：" + best["chain"] + f"　·　{best['first'][5:16]} 至 {best['last'][5:16]}",
                    events=best["path"],
                    action=("trace", e["src"]),
                )
            )
    return out


def fast_in_out(ws, min_amount=100000):
    out, seen = [], set()
    for f in A.fast_in_out(ws, hours=24, ratio=0.8, min_amount=min_amount):
        recs = [ws.by_id[i] for i in f["records"]]
        first_in, outs = recs[0], recs[1:]
        total = sum((Decimal(r["amount"]) for r in outs), Decimal(0))
        key = (f["person"], f["time"][:10])
        if key in seen:
            continue
        seen.add(key)
        events = [ws.event_of_record[r["id"]] for r in recs if r["id"] in ws.event_of_record]
        out.append(
            dict(
                kind="fast",
                tag="快进快出",
                score=(1, -Decimal(f["amount"])),
                time=f["time"],
                people=[f["person"]],
                title=f"{f['person']} 收到 {wan(first_in['amount'])}，{_gap(first_in['time'], outs[0]['time'])}后转出 {wan(total)}",
                detail=f"{f['time'][:16]} 收款；24 小时内转出 {len(outs)} 笔，占收款的 {total / Decimal(f['amount']):.0%}",
                events=events,
                action=("joint", f["person"]),
            )
        )
    return out


def shared_phones(ws):
    out = []
    shared, _ = ws.entities.shared_devices()
    for imei, owners in shared.items():
        names = list(owners)
        out.append(
            dict(
                kind="device",
                tag="同一部手机",
                score=(2, -sum(owners.values())),
                time="",
                people=names,
                title=f"{'、'.join(names)} 的话单使用同一部手机",
                detail=f"IMEI 尾号 {imei[-4:]}：" + "，".join(f"{n} {c} 条" for n, c in owners.items()),
                events=[],
                action=("joint", names[0]),
            )
        )
    return out


def mismatches(ws):
    out = []
    for e in ws.events:
        if e["status"] == "双边存在差异":
            big = e["kind"] == "funds" and e["amount"] and Decimal(e["amount"]) >= 100000
            out.append(
                dict(
                    kind="diff",
                    tag="两份记录不一致",
                    score=(3, -Decimal(e["amount"] or 0)),
                    time=e["time"],
                    people=[n[2:] for n in (e["src"], e["dst"]) if n.startswith("p:")],
                    title=f"{ws.label(e['src'])} → {ws.label(e['dst'])} {value_text(e) if not big else wan(e['amount'])}：双方记录不一致",
                    detail="；".join(n.replace("两侧", "") for n in e["notes"]),
                    events=[e["id"]],
                    action=("joint", ws.label(e["src"]) if e["src"].startswith("p:") else ws.label(e["dst"])),
                )
            )
    return out


def call_then_pay(ws):
    out = []
    for f in A.call_then_transfer(ws, minutes=60, min_amount=100000):
        if "含与交易对手的通话" not in f["title"]:
            continue
        e = ws.event_by_id[f["events"][0]]
        out.append(
            dict(
                kind="call",
                tag="通话后转账",
                score=(4, -Decimal(e["amount"])),
                time=e["time"],
                people=[f["person"]],
                title=f"{ws.label(e['src'])} 转给 {ws.label(e['dst'])} {wan(e['amount'])} 前一小时内双方通过电话",
                detail=f["detail"],
                events=f["events"],
                action=("joint", f["person"]),
            )
        )
    return out


def short_title(lead, person=""):
    """Short wording for the sidebar, relative to the person being analysed."""
    import re

    k, t = lead["kind"], lead["title"]
    if k == "device":
        others = [p for p in lead["people"] if p != person]
        return f"与{'、'.join(others)}共用一部手机"
    if k == "cash":
        m = re.search(r"存入现金 (.+?)，24 小时内经 (\d+) 个账户", t)
        return f"存现 {m[1]}，经 {m[2]} 个账户转走" if m else t
    if k == "fast":
        m = re.search(r"收到 (.+?)，(.+?)后转出", t)
        return f"收到 {m[1]}，{m[2]}后转出" if m else t
    if k == "diff":
        return "双方记录不一致：" + lead["detail"].split("；")[0]
    return t


def all_leads(ws):
    leads = cash_chains(ws) + fast_in_out(ws) + shared_phones(ws) + mismatches(ws) + call_then_pay(ws)
    leads.sort(key=lambda l: l["score"])
    for i, l in enumerate(leads):
        l["id"] = f"L{i + 1}"
    return leads


def top_leads(leads, n=5):
    """Most important lead of each kind first, then the next of each kind, … (variety over repetition)."""
    by_kind = defaultdict(list)
    for l in leads:
        by_kind[l["kind"]].append(l)
    picked, round_ = [], 0
    while len(picked) < n and any(len(v) > round_ for v in by_kind.values()):
        for kind in sorted(by_kind, key=lambda k: by_kind[k][0]["score"]):
            if len(by_kind[kind]) > round_ and len(picked) < n:
                picked.append(by_kind[kind][round_])
        round_ += 1
    return picked


def leads_for(leads, person, n=4):
    return [l for l in leads if person in l["people"]][:n]
