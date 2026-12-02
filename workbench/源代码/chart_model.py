"""Exact source-perspective aggregations for the chart workbench."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

import theme

# incoming = teal, outgoing = blue, unknown direction = neutral grey (see theme.py)
COLORS = [theme.OUT, theme.IN, theme.UNKNOWN]
DIRECTIONS = ["in", "out", "unknown"]


def select_rows(records, person, kind, start, end, currency="CNY"):
    return [
        r
        for r in records
        if (not person or r["owner"] == person)
        and r["kind"] == kind
        and r["time"]
        and start <= r["time"][:10] <= end
        and (kind == "calls" or currency == "*" or r["currency"] == currency)
    ]


def measure(r, metric):
    if metric == "count":
        return Decimal(1)
    if metric == "duration":
        return Decimal(str(r["duration"])) / 60 if r["duration"] is not None and r["duration"] >= 0 else None
    try:
        v = Decimal(r["amount"]) if r["amount"] is not None else None
        return v if r["currency"] and v is not None and v.is_finite() and v >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def peer_label(r):
    if not r["peer_id"]:
        return "对手缺失"
    return (r["peer_name"] or "未记载姓名") + " · " + r["peer_id"][-4:]


def bucket_key(time, granularity):
    if granularity == "day":
        return time[:10]
    if granularity == "week":
        d = datetime.fromisoformat(time[:10])
        return (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")
    return time[:7]


def bucket_range(first, last, granularity):
    if granularity == "month":
        y, mo = map(int, first.split("-"))
        while f"{y:04}-{mo:02}" <= last:
            yield f"{y:04}-{mo:02}"
            mo += 1
            if mo == 13:
                y += 1
                mo = 1
        return
    d, end = datetime.fromisoformat(first), datetime.fromisoformat(last)
    step = timedelta(days=7 if granularity == "week" else 1)
    while d <= end:
        yield d.strftime("%Y-%m-%d")
        d += step


def build_view(rows, analysis, metric="count", top_n=8, granularity="month"):
    if metric == "amount" and len({r["currency"] for r in rows if r["currency"]}) > 1:
        raise ValueError("金额不能跨币种合计")
    unit = {"count": "条", "duration": "分钟", "amount": "元"}[metric]
    kind = rows[0]["kind"] if rows else "calls"
    names = ["呼入", "呼出", "其他"] if kind == "calls" else ["转入", "转出", "方向待核"]
    legend = [dict(name=n, color=c) for n, c in zip(names, [COLORS[1], COLORS[0], COLORS[2]])]
    eligible = [(r, measure(r, metric)) for r in rows]
    eligible = [(r, v) for r, v in eligible if v is not None]
    result = dict(
        analysis=analysis,
        metric=metric,
        unit=unit,
        legend=legend,
        items=[],
        total=str(sum((v for r, v in eligible), Decimal(0))),
        excluded=len(rows) - len(eligible),
        eligible_ids=[r["id"] for r, v in eligible],
    )
    buckets = {}

    def add(key, label, r, v, series=None):
        if key not in buckets:
            buckets[key] = dict(
                key=key, label=label, values=[Decimal(0)] * 3, ids=[], series_ids=[[], [], []]
            )
        b = buckets[key]
        si = DIRECTIONS.index(r["direction"]) if series is None else series
        b["values"][si] += v
        b["ids"].append(r["id"])
        b["series_ids"][si].append(r["id"])

    if analysis == "trend":
        keys = sorted({bucket_key(r["time"], granularity) for r, v in eligible})
        if keys:
            if granularity == "day" and len(list(bucket_range(keys[0], keys[-1], "day"))) > 400:
                granularity = "week"
                keys = sorted({bucket_key(r["time"], granularity) for r, v in eligible})
            for key in bucket_range(keys[0], keys[-1], granularity):
                buckets[key] = dict(
                    key=key,
                    label=key + (" 周" if granularity == "week" else ""),
                    values=[Decimal(0)] * 3,
                    ids=[],
                    series_ids=[[], [], []],
                )
        for r, v in eligible:
            k = bucket_key(r["time"], granularity)
            add(k, k, r, v)
        result["granularity"] = granularity
    elif analysis == "ranking":
        for r, v in eligible:
            key = r["peer_id"] or "missing:" + r["id"]
            add(key, peer_label(r) if r["peer_id"] else f"对手缺失 · 行{r['row']}", r, v)
        ordered = sorted(buckets.values(), key=lambda b: sum(b["values"]), reverse=True)
        if len(ordered) > top_n:
            rest = ordered[top_n:]
            other = dict(
                key="other",
                label=f"其余 {len(rest)} 个对手",
                values=[sum((b["values"][i] for b in rest), Decimal(0)) for i in range(3)],
                ids=sum((b["ids"] for b in rest), []),
                series_ids=[sum((b["series_ids"][i] for b in rest), []) for i in range(3)],
            )
            ordered = ordered[:top_n] + [other]
        buckets = {b["key"]: b for b in ordered}
    elif analysis == "composition":
        for r, v in eligible:
            add(r["direction"], names[DIRECTIONS.index(r["direction"])], r, v)
    elif analysis == "heat":
        for day in range(7):
            for hour in range(24):
                key = f"{day}:{hour}"
                buckets[key] = dict(
                    key=key,
                    label=f"周{'一二三四五六日'[day]} {hour:02}:00",
                    day=day,
                    hour=hour,
                    values=[Decimal(0)] * 3,
                    ids=[],
                    series_ids=[[], [], []],
                )
        for r, v in eligible:
            dt = datetime.fromisoformat(r["time"])
            add(f"{dt.weekday()}:{dt.hour}", "", r, v)
    elif analysis == "scatter":
        for r, v in eligible:
            add(r["id"], r["time"] + " · " + peer_label(r), r, v)
            buckets[r["id"]]["time"] = r["time"]
            buckets[r["id"]]["direction"] = r["direction"]
    elif analysis == "flow":
        if metric != "amount":
            raise ValueError("净资金流向使用金额")
        admitted = [(r, v) for r, v in eligible if r["peer_id"] and r["direction"] in ("in", "out")]
        # rows without a counterparty account (cash, fees, …) are shown in grey, never in the net totals
        for side in ("in", "out"):
            groups = {}
            for r, v in eligible:
                if not r["peer_id"] and r["direction"] == side:
                    g = groups.setdefault(r.get("category") or "对手缺失", dict(value=Decimal(0), ids=[]))
                    g["value"] += v
                    g["ids"].append(r["id"])
            result["unattributed_" + side] = [
                dict(key=f"un-{side}-{k}", label=k, value=str(g["value"]), ids=g["ids"])
                for k, g in sorted(groups.items(), key=lambda kv: -kv[1]["value"])
            ]
        result["excluded"] = len(rows) - len(admitted)
        result["eligible_ids"] = [r["id"] for r, v in admitted]
        for r, v in admitted:
            add(r["peer_id"], peer_label(r), r, v)
        sides = {"incoming": [], "outgoing": []}
        for b in buckets.values():
            net = b["values"][0] - b["values"][1]
            if net:
                sides["incoming" if net > 0 else "outgoing"].append(
                    dict(key=b["key"], label=b["label"], value=str(abs(net)), ids=b["ids"])
                )
        for side, items in sides.items():
            items.sort(key=lambda i: Decimal(i["value"]), reverse=True)
            if len(items) > top_n:
                rest = items[top_n:]
                items = items[:top_n] + [
                    dict(
                        key="other-" + side,
                        label=f"其余 {len(rest)} 个对手",
                        value=str(sum((Decimal(i["value"]) for i in rest), Decimal(0))),
                        ids=sum((i["ids"] for i in rest), []),
                    )
                ]
            result[side] = items
        result["net_in"] = str(sum((Decimal(i["value"]) for i in result["incoming"]), Decimal(0)))
        result["net_out"] = str(sum((Decimal(i["value"]) for i in result["outgoing"]), Decimal(0)))
        result["net_change"] = str(Decimal(result["net_in"]) - Decimal(result["net_out"]))
    else:
        raise ValueError(analysis)
    for i, entry in enumerate(legend):
        entry["empty"] = not any(b["values"][i] for b in buckets.values())
    for b in buckets.values():
        b["values"] = [str(x) for x in b["values"]]
    result["items"] = list(buckets.values())
    return result
