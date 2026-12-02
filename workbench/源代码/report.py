"""Self-contained HTML case report (open in any browser, print to PDF)."""

import base64
import html
from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import QBuffer, QByteArray, QIODevice

import analysis as A
import theme


def png_data(widget):
    if widget is None or widget.width() < 10:
        return ""
    image = widget.grab()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(bytes(data)).decode()


def table(headers, rows):
    esc = html.escape
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def build(ws, scope, images=(), notes="", trace=None):
    esc = html.escape
    s = ws.summary()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    parts = [f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>通联资金分析报告</title>
<style>
body{{font-family:"Microsoft YaHei UI","PingFang SC",system-ui,sans-serif;color:{theme.INK};max-width:1100px;margin:32px auto;padding:0 24px;line-height:1.6}}
h1{{margin-bottom:0}} h2{{border-bottom:1px solid {theme.GRID};padding-bottom:4px;margin-top:32px}}
.muted{{color:{theme.INK_2};font-size:13px}} .cards{{display:flex;gap:12px;flex-wrap:wrap}}
.card{{border:1px solid {theme.GRID};border-radius:6px;padding:10px 14px;min-width:140px}} .card b{{font-size:22px;display:block}}
table{{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}} th{{background:#f4f7fa;text-align:left;color:{theme.INK_2}}}
th,td{{border-bottom:1px solid {theme.GRID};padding:5px 8px;vertical-align:top}} img{{max-width:100%;border:1px solid {theme.GRID};border-radius:6px}}
.warn{{color:{theme.WARN}}} @media print{{h2{{page-break-after:avoid}}}}
</style></head><body>
<h1>通联资金分析报告</h1><p class="muted">生成时间 {now} · 分析范围：{esc(scope['person'] or '全部人物')}，{esc(scope['start'])} 至 {esc(scope['end'])}
<br>说明：人物按源文件标签归组，身份未核实；模式检测结果为待核查线索，不构成结论。</p>"""]
    if notes:
        parts.append(f"<h2>分析备注</h2><p>{esc(notes)}</p>")
    parts.append("<h2>数据概况</h2><div class='cards'>")
    for cap, val in [
        ("源文件", s["files"]),
        ("来源记录", f"{s['records']:,}"),
        ("人物", s["people"]),
        ("去重后事件", f"{s['events']:,}"),
        ("双边匹配", s["matched"]),
        ("需核对记录", s["issue_records"]),
    ]:
        parts.append(f"<div class='card'><span class='muted'>{cap}</span><b>{val}</b></div>")
    parts.append("</div>")
    profiles = [A.person_profile(ws, p) for p in ws.people]
    parts.append(
        "<h2>人物</h2>"
        + table(
            ["人物", "号码", "卡号", "通话", "交易", "转入合计（元）", "转出合计（元）", "设备", "备注"],
            [
                [
                    p["label"],
                    "、".join(p["phones"]),
                    "、".join(p["cards"]),
                    p["calls"],
                    p["funds"],
                    f"{p['total_in']:,.2f}",
                    f"{p['total_out']:,.2f}",
                    len(p["devices"]),
                    p["alias_note"],
                ]
                for p in profiles
            ],
        )
    )
    for title, src in images:
        if src:
            parts.append(f"<h2>{esc(title)}</h2><img src='{src}' alt='{esc(title)}'>")
    if trace and trace.get("paths"):
        parts.append(
            "<h2>资金追踪结果</h2>"
            + table(
                ["跳数", "路径", "开始", "结束", "首笔金额", "末笔金额"],
                [
                    [p["hops"], p["chain"], p["first"], p["last"], p["start_amount"], p["end_amount"]]
                    for p in trace["paths"][:30]
                ],
            )
        )
    events = ws.query_events(scope["person"] or None, tuple(scope["kinds"]), scope["start"], scope["end"])
    edges = sorted(
        A.aggregate(events).values(),
        key=lambda e: (e["kind"] != "funds", -float(e["amount"]) if e["kind"] == "funds" else -e["count"]),
    )
    parts.append(
        "<h2>主要往来关系</h2>"
        + table(
            ["类别", "发起方", "接收方", "次数/笔数", "金额合计（元）", "时间范围", "核对"],
            [
                [
                    theme.KIND_NAME[e["kind"]],
                    ws.label(e["src"]),
                    ws.label(e["dst"]),
                    e["count"],
                    f"{e['amount']:,.2f}" if e["kind"] == "funds" else "—",
                    f"{e['first'][:10]} – {e['last'][:10]}",
                    f"⚠ {e['issues']}" if e["issues"] else "",
                ]
                for e in edges[:40]
            ],
        )
    )
    parts.append("<h2>模式检测（线索）</h2>")
    for key, name, desc, fn in A.PATTERNS:
        found = [
            f
            for f in fn(ws)
            if scope["start"] <= f["time"][:10] <= scope["end"]
            and (not scope["person"] or scope["person"] in f["person"] or scope["person"] in f["title"])
        ]
        parts.append(f"<p><b>{esc(name)}</b>：{len(found)} 条 <span class='muted'>（{esc(desc)}）</span></p>")
        if found:
            parts.append(
                table(
                    ["时间", "人物", "发现", "说明"],
                    [[f["time"], f["person"], f["title"], f["detail"]] for f in found[:8]],
                )
            )
    shared, multi = ws.entities.shared_devices()
    if shared:
        parts.append(
            "<h2>设备关联</h2>"
            + table(
                ["IMEI", "出现在"],
                [[k, "、".join(f"{o}（{n} 条）" for o, n in v.items())] for k, v in shared.items()],
            )
        )
    parts.append(
        "<h2>数据核对</h2>" + table(["问题", "记录数"], sorted(s["issues"].items(), key=lambda kv: -kv[1]))
    )
    parts.append(
        "<h2>源文件与校验值</h2>"
        + table(
            ["文件", "类型", "人物标签", "行数", "方向规则", "SHA-256"],
            [
                [
                    f["name"],
                    "话单" if f["kind"] == "calls" else "账单",
                    f["owner"],
                    f["rows"],
                    "金额符号（模板）" if f["direction_rule"] == "amount_sign" else "方向列",
                    f["sha256"],
                ]
                for f in ws.files.values()
            ],
        )
    )
    parts.append(
        "<p class='muted'>本报告由通联资金分析工作台生成。原始文件只读，所有统计可在工作台中回溯到源文件行号。</p></body></html>"
    )
    return "".join(parts)
