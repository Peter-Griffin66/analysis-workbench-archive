"""Analyses over matched events. Every result carries the record/event ids it was built from."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from entities import node_kind


def dec(v):
    return Decimal(v) if v not in (None, "") else Decimal(0)


def ts(t):
    return datetime.strptime(t, "%Y-%m-%d %H:%M:%S")


def money(v):
    v = Decimal(v)
    if abs(v) >= 100000000:
        return f"{v / 100000000:,.2f} 亿"
    if abs(v) >= 10000:
        return f"{v / 10000:,.2f} 万"
    return f"{v:,.2f}"


# ---------------------------------------------------------------- network


def aggregate(events):
    edges = {}
    for e in events:
        key = (e["src"], e["dst"], e["kind"])
        a = edges.setdefault(
            key,
            dict(
                src=e["src"],
                dst=e["dst"],
                kind=e["kind"],
                count=0,
                amount=Decimal(0),
                duration=0,
                ids=[],
                issues=0,
                directed=e["directed"],
                first=e["time"],
                last=e["time"],
                two_sided=0,
            ),
        )
        a["count"] += 1
        a["amount"] += dec(e["amount"]) if e["kind"] == "funds" else 0
        a["duration"] += e["duration"] or 0
        a["ids"].append(e["id"])
        a["issues"] += bool(e["issues"])
        a["two_sided"] += len(e["records"]) == 2
        a["directed"] = a["directed"] and e["directed"]
        a["first"], a["last"] = min(a["first"], e["time"]), max(a["last"], e["time"])
    return edges


def weight(edge):
    return float(edge["amount"]) if edge["kind"] == "funds" else float(edge["count"])


def network(
    ws,
    person=None,
    kinds=("calls", "funds"),
    start="",
    end="",
    depth=1,
    top_n=10,
    min_count=1,
    min_amount=0,
    show_pseudo=True,
    group_unnamed=False,
):
    """Nodes and aggregated edges around ``person`` (or between all imported people).

    ``group_unnamed`` folds counterparties without any recorded name into one "未登记号码 ×N" node,
    so the picture shows the people an analyst can identify first.

    To keep the picture readable each node shows at most ``top_n`` counterparties per record type;
    the rest fold into one "其余 N 个对手" node that still carries every event id."""
    events = ws.query_events(None, kinds, start, end)
    if not show_pseudo:
        events = [e for e in events if not (e["src"].startswith("c:") or e["dst"].startswith("c:"))]
    edges = aggregate(events)
    edges = {
        k: e
        for k, e in edges.items()
        if e["count"] >= min_count and (e["kind"] == "calls" or e["amount"] >= Decimal(str(min_amount)))
    }
    adjacency = defaultdict(list)
    for k, e in edges.items():
        adjacency[e["src"]].append(k)
        adjacency[e["dst"]].append(k)

    if person:
        seeds = ["p:" + person]
    else:
        seeds = ["p:" + p for p in ws.people]
        top_n = min(top_n, 4)  # overview of everyone: keep it readable
    keep_nodes, keep_edges, level = set(seeds), set(), {s: 0 for s in seeds}
    folded = {}
    frontier = list(seeds)
    for hop in range(1, (depth if person else 1) + 1):
        nxt = []
        for node in frontier:
            for kind in kinds:
                ks = [k for k in adjacency[node] if k[2] == kind]
                ks.sort(key=lambda k: weight(edges[k]), reverse=True)
                if not person:
                    # overview: always keep links between imported people, top_n externals per person
                    inner = [k for k in ks if k[0].startswith("p:") and k[1].startswith("p:")]
                    outer = [k for k in ks if k not in inner]
                    shown, rest = inner + outer[:top_n], outer[top_n:]
                else:
                    unnamed = []
                    if group_unnamed:
                        other_of = lambda k: k[1] if k[0] == node else k[0]  # noqa: E731
                        unnamed = [
                            k
                            for k in ks
                            if other_of(k).startswith("x:")
                            and not ws.entities.peer_names.get(other_of(k)[2:])
                        ]
                        ks = [k for k in ks if k not in unnamed]
                    shown, rest = ks[:top_n], ks[top_n:]
                    if unnamed:
                        word = "号码" if kind == "calls" else "账户"
                        folded[f"o:{kind}:{node}|未登记{word} ×{len(unnamed)}"] = dict(
                            node=node, kind=kind, edges=unnamed
                        )
                for k in shown:
                    keep_edges.add(k)
                    other = k[1] if k[0] == node else k[0]
                    if other not in keep_nodes:
                        keep_nodes.add(other)
                        level[other] = hop
                        nxt.append(other)
                if rest:
                    okey = f"o:{kind}:{node}|其余 {len(rest)} 个{'号码' if kind == 'calls' else '对手'}"
                    folded[okey] = dict(node=node, kind=kind, edges=rest)
        frontier = [n for n in nxt if not n.startswith("c:")]

    nodes = {}
    for n in keep_nodes:
        nodes[n] = dict(
            key=n,
            label=ws.label(n),
            kind=node_kind(n),
            level=level.get(n, 0),
            calls=0,
            amount=Decimal(0),
            ids=[],
        )
    out_edges = []
    for k in keep_edges:
        e = dict(edges[k])
        out_edges.append(e)
        for n in (e["src"], e["dst"]):
            nodes[n]["calls"] += e["count"] if e["kind"] == "calls" else 0
            nodes[n]["amount"] += e["amount"]
    for okey, f in folded.items():
        ids = [i for k in f["edges"] for i in edges[k]["ids"]]
        amount = sum((edges[k]["amount"] for k in f["edges"]), Decimal(0))
        count = sum(edges[k]["count"] for k in f["edges"])
        nodes[okey] = dict(
            key=okey,
            label=okey.split("|", 1)[1],
            kind="other",
            level=level.get(f["node"], 0) + 1,
            calls=0,
            amount=amount,
            ids=ids,
        )
        out_edges.append(
            dict(
                src=f["node"],
                dst=okey,
                kind=f["kind"],
                count=count,
                amount=amount,
                duration=0,
                ids=ids,
                issues=0,
                directed=False,
                first="",
                last="",
                two_sided=0,
            )
        )
    return dict(nodes=list(nodes.values()), edges=out_edges, center=seeds[0] if person else "")


# ---------------------------------------------------------------- money trace


def trace(
    ws,
    start_key,
    direction="down",
    max_hops=4,
    window_hours=72,
    min_amount=10000,
    tolerance=None,
    start="",
    end="",
    max_paths=400,
):
    """Follow money hop by hop, forward (down) or backward (up) in time.

    Each next hop must happen after the previous one (before it, upstream) and within ``window_hours``.
    ``tolerance`` (e.g. 0.3) optionally requires the next amount to be no more than (1+tolerance) times
    the previous amount, so unrelated larger payments are not chained."""
    funds = [
        e
        for e in ws.query_events(None, ("funds",), start, end)
        if e["directed"] and dec(e["amount"]) >= Decimal(str(min_amount))
    ]
    out_by, in_by = defaultdict(list), defaultdict(list)
    for e in funds:
        out_by[e["src"]].append(e)
        in_by[e["dst"]].append(e)
    window = timedelta(hours=window_hours)
    paths = []

    def walk(node, when, amount, path, visited):
        if len(paths) >= max_paths:
            return
        extended = False
        if len(path) < max_hops and not (path and node.startswith("c:")):
            candidates = out_by[node] if direction == "down" else in_by[node]
            for e in sorted(candidates, key=lambda e: e["time"]):
                t = ts(e["time"])
                if when is not None:
                    if direction == "down" and not (when <= t <= when + window):
                        continue
                    if direction == "up" and not (when - window <= t <= when):
                        continue
                a = dec(e["amount"])
                if amount is not None and tolerance is not None and a > amount * Decimal(str(1 + tolerance)):
                    continue
                nxt = e["dst"] if direction == "down" else e["src"]
                if nxt in visited:
                    continue
                extended = True
                walk(nxt, t, a, path + [e["id"]], visited | {nxt})
        if not extended and path:
            paths.append(path)

    walk(start_key, None, None, [], {start_key})
    used, hop = {}, {start_key: 0}
    for p in paths:
        for i, eid in enumerate(p, 1):
            used[eid] = min(used.get(eid, i), i)
            e = ws.event_by_id[eid]
            n = e["dst"] if direction == "down" else e["src"]
            hop[n] = min(hop.get(n, i), i)
    summary = []
    for p in sorted(paths, key=lambda p: (-len(p), -float(dec(ws.event_by_id[p[-1]]["amount"])))):
        es = [ws.event_by_id[i] for i in p]
        chain = [es[0]["src"] if direction == "down" else es[0]["dst"]] + [
            e["dst"] if direction == "down" else e["src"] for e in es
        ]
        summary.append(
            dict(
                path=p,
                hops=len(p),
                chain=" → ".join(ws.label(n) for n in (chain if direction == "down" else chain)),
                first=es[0]["time"],
                last=es[-1]["time"],
                start_amount=es[0]["amount"],
                end_amount=es[-1]["amount"],
                issues=sum(bool(e["issues"]) for e in es),
            )
        )
    return dict(paths=summary, events=used, hops=hop, truncated=len(paths) >= max_paths)


# ---------------------------------------------------------------- patterns


def finding(kind, person, time, title, detail, amount=None, records=(), events=()):
    return dict(
        kind=kind,
        person=person,
        time=time,
        title=title,
        detail=detail,
        amount=amount,
        records=list(records),
        events=list(events),
    )


def fast_in_out(ws, hours=24, ratio=0.8, min_amount=50000):
    """Money that arrives and leaves the same account quickly (快进快出)."""
    out = []
    for person in ws.people:
        rows = sorted(
            (
                r
                for r in ws.records
                if r["owner"] == person
                and r["kind"] == "funds"
                and r["time"]
                and r.get("amount")
                and r["direction"] in ("in", "out")
            ),
            key=lambda r: r["time"],
        )
        for i, r in enumerate(rows):
            amount = dec(r["amount"])
            if r["direction"] != "in" or amount < Decimal(str(min_amount)):
                continue
            limit = ts(r["time"]) + timedelta(hours=hours)
            outs = [x for x in rows[i + 1 :] if x["direction"] == "out" and ts(x["time"]) <= limit]
            total = sum((dec(x["amount"]) for x in outs), Decimal(0))
            if outs and total >= amount * Decimal(str(ratio)):
                gap = ts(outs[0]["time"]) - ts(r["time"])
                out.append(
                    finding(
                        "快进快出",
                        person,
                        r["time"],
                        f"{money(amount)} 转入后 {hours} 小时内转出 {money(total)}",
                        f"转出比例 {total / amount:.0%}；首笔转出间隔 {int(gap.total_seconds() // 60)} 分钟；转出 {len(outs)} 笔",
                        str(amount),
                        [r["id"]] + [x["id"] for x in outs],
                    )
                )
    return out


def round_amounts(ws, unit=10000, min_amount=50000):
    out = []
    for e in ws.events:
        if e["kind"] == "funds" and e["amount"]:
            a = dec(e["amount"])
            if a >= Decimal(str(min_amount)) and a % Decimal(unit) == 0:
                out.append(
                    finding(
                        "整数金额",
                        "、".join(e["owners"]),
                        e["time"],
                        f"{ws.label(e['src'])} → {ws.label(e['dst'])}  {money(a)}",
                        f"金额为 {unit:,} 的整数倍；{e['status']}",
                        str(a),
                        e["records"],
                        [e["id"]],
                    )
                )
    return out


def night_activity(ws, start_hour=0, end_hour=6, kinds=("calls", "funds")):
    out = []
    for e in ws.events:
        if e["kind"] in kinds and start_hour <= ts(e["time"]).hour < end_hour:
            what = (
                f"{e['duration']} 秒"
                if e["kind"] == "calls"
                else money(dec(e["amount"])) if e["amount"] else ""
            )
            out.append(
                finding(
                    "夜间活动",
                    "、".join(e["owners"]),
                    e["time"],
                    f"{'通话' if e['kind'] == 'calls' else '交易'} {ws.label(e['src'])} → {ws.label(e['dst'])}  {what}",
                    f"发生在 {start_hour:02}:00–{end_hour:02}:00",
                    e["amount"],
                    e["records"],
                    [e["id"]],
                )
            )
    return out


def fan_in_out(ws, days=7, min_sources=5, max_targets=2, ratio=0.7):
    """Many sources pay in, then few targets receive most of it (分散转入、集中转出)."""
    out = []
    for person in ws.people:
        key = "p:" + person
        fs = sorted(
            (
                e
                for e in ws.events
                if e["kind"] == "funds" and e["directed"] and key in (e["src"], e["dst"]) and e["amount"]
            ),
            key=lambda e: e["time"],
        )
        reported_until = None
        for i, e in enumerate(fs):
            start = ts(e["time"])
            if reported_until and start <= reported_until:
                continue
            window = [x for x in fs[i:] if ts(x["time"]) <= start + timedelta(days=days)]
            ins = [x for x in window if x["dst"] == key]
            outs = [x for x in window if x["src"] == key]
            sources = {x["src"] for x in ins}
            targets = {x["dst"] for x in outs}
            tin = sum((dec(x["amount"]) for x in ins), Decimal(0))
            tout = sum((dec(x["amount"]) for x in outs), Decimal(0))
            if (
                len(sources) >= min_sources
                and 0 < len(targets) <= max_targets
                and tin
                and tout >= tin * Decimal(str(ratio))
            ):
                reported_until = start + timedelta(days=days)
                out.append(
                    finding(
                        "分散转入集中转出",
                        person,
                        e["time"],
                        f"{days} 天内 {len(sources)} 个来源转入 {money(tin)}，转出到 {len(targets)} 个对象 {money(tout)}",
                        "转出对象：" + "、".join(ws.label(t) for t in targets),
                        str(tin),
                        [r for x in window for r in x["records"]],
                        [x["id"] for x in window],
                    )
                )
    return out


def cycles(ws, max_len=4, min_amount=0):
    """Money that comes back to where it started (资金回流), on aggregated transfer links."""
    edges = aggregate(
        [
            e
            for e in ws.events
            if e["kind"] == "funds"
            and e["directed"]
            and not e["src"].startswith("c:")
            and not e["dst"].startswith("c:")
        ]
    )
    adj = defaultdict(list)
    for (s, d, _), e in edges.items():
        if e["amount"] >= Decimal(str(min_amount)):
            adj[s].append(d)
    order = {n: i for i, n in enumerate(sorted(set(adj) | {d for v in adj.values() for d in v}))}
    found = []

    def dfs(startn, node, path):
        for nxt in adj[node]:
            if nxt == startn and len(path) >= 2:
                found.append(list(path))
            elif nxt not in path and order[nxt] > order[startn] and len(path) < max_len:
                dfs(startn, nxt, path + [nxt])

    for n in sorted(adj, key=order.get):
        dfs(n, n, [n])

    def bottleneck(c):
        return min(edges[(a, b, "funds")]["amount"] for a, b in zip(c, c[1:] + c[:1]))

    found.sort(key=bottleneck, reverse=True)
    out = []
    for c in found[:200]:
        ids = [i for a, b in zip(c, c[1:] + c[:1]) for i in edges[(a, b, "funds")]["ids"]]
        total = min(edges[(a, b, "funds")]["amount"] for a, b in zip(c, c[1:] + c[:1]))
        people = [ws.label(n) for n in c]
        out.append(
            finding(
                "资金回流",
                "、".join(p for n, p in zip(c, people) if n.startswith("p:")),
                ws.event_by_id[ids[0]]["time"],
                " → ".join(people + people[:1]),
                f"环路 {len(c)} 个节点；各段累计金额中最小 {money(total)}（未要求时间先后，需结合明细核对）",
                str(total),
                [r for i in ids for r in ws.event_by_id[i]["records"]],
                ids,
            )
        )
    return out


def call_then_transfer(ws, minutes=60, min_amount=10000):
    """Transfers preceded by a call of the payer (or with the payee) within ``minutes``."""
    calls_by = defaultdict(list)
    for e in ws.events:
        if e["kind"] == "calls":
            for n in (e["src"], e["dst"]):
                if n.startswith("p:"):
                    calls_by[n].append(e)
    out = []
    for e in ws.events:
        if e["kind"] != "funds" or not e["amount"] or dec(e["amount"]) < Decimal(str(min_amount)):
            continue
        t = ts(e["time"])
        for payer_side in (e["src"], e["dst"]):
            if not payer_side.startswith("p:"):
                continue
            near = [
                c
                for c in calls_by[payer_side]
                if timedelta(0) <= t - ts(c["time"]) <= timedelta(minutes=minutes)
            ]
            if not near:
                continue
            other = e["dst"] if payer_side == e["src"] else e["src"]
            same = [c for c in near if other in (c["src"], c["dst"])]
            detail = "；".join(
                f"{c['time'][11:]} {ws.label(c['src'])}→{ws.label(c['dst'])} {c['duration'] or '?'}秒"
                for c in near[:4]
            )
            out.append(
                finding(
                    "通话后交易",
                    ws.label(payer_side),
                    e["time"],
                    f"{ws.label(e['src'])} → {ws.label(e['dst'])} {money(dec(e['amount']))}，之前 {minutes} 分钟内 {ws.label(payer_side)} 有 {len(near)} 次通话"
                    + ("（含与交易对手的通话）" if same else ""),
                    detail,
                    e["amount"],
                    e["records"] + [r for c in near for r in c["records"]],
                    [e["id"]] + [c["id"] for c in near],
                )
            )
            break
    return out


PATTERNS = [
    ("fast", "快进快出", "大额转入后短时间内大部分转出", fast_in_out),
    ("fan", "分散转入集中转出", "多个来源转入后集中转给少数对象", fan_in_out),
    ("cycle", "资金回流", "资金经过若干账户回到起点", cycles),
    ("call", "通话后交易", "交易发生前一段时间内有通话", call_then_transfer),
    ("round", "整数金额", "大额整万交易", round_amounts),
    ("night", "夜间活动", "00:00–06:00 的通话与交易", night_activity),
]


# ---------------------------------------------------------------- contacts, location, devices


def common_contacts(ws, persons, kinds=("calls", "funds"), start="", end=""):
    per = {}
    for p in persons:
        c = defaultdict(lambda: dict(count=0, amount=Decimal(0), duration=0, ids=[]))
        key = "p:" + p
        for e in ws.query_events(p, kinds, start, end):
            other = e["dst"] if e["src"] == key else e["src"]
            if other.startswith("c:") or other == key:
                continue
            v = c[other]
            v["count"] += 1
            v["amount"] += dec(e["amount"]) if e["kind"] == "funds" else 0
            v["duration"] += e["duration"] or 0
            v["ids"].append(e["id"])
        per[p] = c
    shared = Counter(n for c in per.values() for n in c)
    rows = []
    for node, n in shared.most_common():
        if n < 2:
            continue
        rows.append(
            dict(
                node=node,
                label=ws.entities.full_label(node),
                persons=n,
                per={p: per[p].get(node) for p in persons},
                ids=[i for p in persons if node in per[p] for i in per[p][node]["ids"]],
            )
        )
    matrix = {(a, b): len(set(per[a]) & set(per[b])) for a in persons for b in persons}
    return dict(rows=rows, matrix=matrix, totals={p: len(per[p]) for p in persons})


def station_of(r):
    return f"{r.get('lac')}-{r.get('cell')}" if r.get("lac") and r.get("cell") else ""


def station_track(ws, person, start="", end=""):
    rows = [r for r in ws.query_records(person, ("calls",), start, end) if station_of(r)]
    counts = Counter(station_of(r) for r in rows)
    return dict(
        points=[(r["time"], station_of(r), r["id"], r.get("place", "")) for r in rows],
        stations=counts.most_common(),
    )


def colocation(ws, minutes=30, start="", end=""):
    """Two people's phones served by the same cell within ``minutes`` (伴随)."""
    by_station = defaultdict(list)
    for r in ws.query_records(None, ("calls",), start, end):
        s = station_of(r)
        if s:
            by_station[s].append(r)
    out = []
    win = timedelta(minutes=minutes)
    for s, rows in by_station.items():
        rows.sort(key=lambda r: r["time"])
        for i, a in enumerate(rows):
            ta = ts(a["time"])
            for b in rows[i + 1 :]:
                tb = ts(b["time"])
                if tb - ta > win:
                    break
                if b["owner"] != a["owner"]:
                    out.append(
                        finding(
                            "同基站伴随",
                            f"{a['owner']}、{b['owner']}",
                            a["time"],
                            f"{a['owner']} 与 {b['owner']} 在基站 {s} 先后出现",
                            f"{a['time']} / {b['time']}，间隔 {int((tb - ta).total_seconds() // 60)} 分钟；通话地 {a.get('place') or '—'}",
                            None,
                            [a["id"], b["id"]],
                        )
                    )
    return out


def balance_series(ws, person):
    rows = sorted(
        (
            r
            for r in ws.records
            if r["owner"] == person and r["kind"] == "funds" and r.get("balance") is not None and r["time"]
        ),
        key=lambda r: r["time"],
    )
    return [(r["time"], Decimal(r["balance"]), r["id"]) for r in rows]


def person_profile(ws, person):
    p = ws.entities.persons[person]
    recs = [r for r in ws.records if r["owner"] == person]
    calls = [r for r in recs if r["kind"] == "calls"]
    funds = [r for r in recs if r["kind"] == "funds"]
    tin = sum((dec(r["amount"]) for r in funds if r["direction"] == "in" and r.get("amount")), Decimal(0))
    tout = sum((dec(r["amount"]) for r in funds if r["direction"] == "out" and r.get("amount")), Decimal(0))
    times = sorted(r["time"] for r in recs if r["time"])
    return dict(
        p.summary(),
        calls=len(calls),
        funds=len(funds),
        total_in=tin,
        total_out=tout,
        first=times[0] if times else "",
        last=times[-1] if times else "",
        issues=sum(bool(r["issues"]) for r in recs),
    )
