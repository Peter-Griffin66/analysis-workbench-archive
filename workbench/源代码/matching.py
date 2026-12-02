"""Automatic two-sided matching.

When both parties of a call or a transfer were imported, the same event appears once in each file.
Matching pairs those rows into one *event* so totals are not double counted, while every source row and
every disagreement (time offset, duration, missing currency) is kept and shown. Nothing is averaged or
overwritten.

Rules (configurable through ``MatchSettings``):
  calls: same caller -> callee, start times within ``call_seconds`` and durations within ``duration_seconds``
  funds: same payer -> payee and the same amount, times within ``fund_seconds``; an identical
         transaction serial number also matches.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass
class MatchSettings:
    call_seconds: int = 120
    duration_seconds: int = 10
    fund_seconds: int = 600


def ts(t):
    return datetime.strptime(t, "%Y-%m-%d %H:%M:%S").timestamp() if t else None


def endpoints(r, entities):
    """(source node, target node, directed, basis) for one record, from its own viewpoint."""
    own = "p:" + r["owner"]
    peer, basis = entities.resolve(r.get("peer_id", ""))
    if not peer:
        if r["kind"] == "funds":
            peer = f"c:{r.get('category') or '对手缺失'}:{r['owner']}"
        else:
            peer = f"x:未知号码·{r['id']}"
    if r["direction"] == "in":
        return peer, own, True, basis
    if r["direction"] == "out":
        return own, peer, True, basis
    return own, peer, False, basis


def build_events(records, entities, settings=None):
    s = settings or MatchSettings()
    rows = [r for r in records if r.get("time")]
    info = {}
    for r in rows:
        src, dst, directed, basis = endpoints(r, entities)
        info[r["id"]] = dict(src=src, dst=dst, directed=directed, basis=basis, t=ts(r["time"]))

    # candidate pairs: same kind, same directed endpoints, both persons imported, different files
    buckets = {}
    for r in rows:
        i = info[r["id"]]
        if i["directed"] and i["src"].startswith("p:") and i["dst"].startswith("p:"):
            buckets.setdefault((r["kind"], i["src"], i["dst"]), []).append(r)
    pairs = []
    for (kind, src, dst), group in buckets.items():
        left = [r for r in group if "p:" + r["owner"] == src]
        right = [r for r in group if "p:" + r["owner"] == dst]
        for a in left:
            for b in right:
                # the two sides of one event live in two different files; when someone moves money
                # between their own accounts (src == dst) one row must be the outgoing side
                if a["id"] == b["id"] or a["path"] == b["path"]:
                    continue
                if src == dst and not (a["direction"] == "out" and b["direction"] == "in"):
                    continue
                dt = abs(info[a["id"]]["t"] - info[b["id"]]["t"])
                if kind == "calls":
                    ok = dt <= s.call_seconds and (
                        a["duration"] is None
                        or b["duration"] is None
                        or abs(a["duration"] - b["duration"]) <= s.duration_seconds
                    )
                else:
                    same_serial = a.get("serial") and a.get("serial") == b.get("serial")
                    same_amount = (
                        a.get("amount") and b.get("amount") and Decimal(a["amount"]) == Decimal(b["amount"])
                    )
                    ok = same_serial or (same_amount and dt <= s.fund_seconds)
                if ok:
                    pairs.append((dt, a["id"], b["id"]))
    pairs.sort()
    partner = {}
    for dt, a, b in pairs:
        if a not in partner and b not in partner:
            partner[a], partner[b] = b, a

    by_id = {r["id"]: r for r in rows}
    events, seen = [], set()
    for r in sorted(rows, key=lambda r: (r["time"], r["id"])):
        if r["id"] in seen:
            continue
        group = [r] + ([by_id[partner[r["id"]]]] if r["id"] in partner else [])
        seen.update(x["id"] for x in group)
        i = info[r["id"]]
        events.append(make_event(len(events) + 1, group, i, entities))
    return events


def make_event(n, group, i, entities):
    r = group[0]
    issues = sorted({x for g in group for x in g["issues"]})
    notes = sorted({x for g in group for x in g.get("notes", [])})
    status = "单边记录"
    if len(group) == 2:
        a, b = group
        diffs = []
        if a["time"] != b["time"]:
            diffs.append(f"两侧时间相差 {int(abs(ts(a['time']) - ts(b['time'])))} 秒")
        if r["kind"] == "calls" and a["duration"] != b["duration"]:
            diffs.append(f"两侧时长 {a['duration']} / {b['duration']} 秒")
        if r["kind"] == "funds" and a.get("currency") != b.get("currency"):
            diffs.append("两侧币种不一致：" + " / ".join(x.get("currency") or "缺失" for x in group))
        status = "双边一致" if not diffs else "双边存在差异"
        issues = sorted(set(issues) | {"双边差异"} if diffs else set(issues))
        notes = sorted(set(notes) | set(diffs))
    elif i["dst"].startswith("p:") and i["src"].startswith("p:"):
        status = "单边记录（对方文件未见对应行）"
    if i["basis"].startswith("候选"):
        issues = sorted(set(issues) | {"身份候选匹配"})
        notes = sorted(set(notes) | {i["basis"]})
    amounts = [x["amount"] for x in group if x.get("amount") is not None]
    durations = [x["duration"] for x in group if x.get("duration") is not None]
    currencies = [x.get("currency") for x in group if x.get("currency")]
    return dict(
        id=f"E{n:05d}",
        kind=r["kind"],
        src=i["src"],
        dst=i["dst"],
        directed=i["directed"],
        time=min(x["time"] for x in group),
        end_time=max(x["time"] for x in group),
        amount=amounts[0] if amounts else None,
        duration=max(durations) if durations else None,
        currency=currencies[0] if currencies else "",
        records=[x["id"] for x in group],
        owners=sorted({x["owner"] for x in group}),
        status=status,
        issues=issues,
        notes=notes,
        basis=i["basis"],
        category=r.get("category", "") if not r.get("peer_id") else "",
    )
