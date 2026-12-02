"""Generic Excel import for call records (话单) and bank statements (账单).

Pipeline: inspect file -> detect record type and column mapping -> apply a saved template
(explicit, auditable rules such as "direction comes from the amount sign") -> normalise
with ``cleaning_model.clean_batch`` -> enrich with every useful column.

Source workbooks are opened read-only and never modified.
"""

import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from app_paths import ROOT
from cleaning_model import clean_batch

TEMPLATE_FILE = ROOT / "导入模板.json"

# canonical field -> accepted header names (first match wins)
FIELDS = {
    "calls": {
        "time": ["通话时间", "开始时间", "通话开始时间"],
        "own_id": ["用户号码", "本人号码", "主叫号码(本机)"],
        "peer_id": ["对方号码", "对端号码"],
        "direction": ["呼叫类型", "通话类型", "主被叫"],
        "duration": ["通话时长", "时长", "通话时长(秒)"],
        "own_name": ["用户机主信息", "机主姓名", "本人姓名"],
        "peer_name": ["对方机主信息", "对方姓名"],
        "service": ["业务类型"],
        "own_home": ["用户号码归属地"],
        "peer_home": ["对方号码归属地"],
        "place": ["用户通话地", "通话地"],
        "lac": ["用户lac", "LAC", "lac", "位置区"],
        "cell": ["用户基站", "基站", "CI", "小区号"],
        "imei": ["用户imei", "IMEI", "imei"],
    },
    "funds": {
        "time": ["交易时间", "交易日期"],
        "own_id": ["本人卡号", "本人账号", "交易卡号", "查询卡号"],
        "peer_id": ["对方卡号", "对方账号", "对手账号"],
        "direction": ["存取类型", "借贷标志", "收付标志", "收支类型"],
        "amount": ["交易金额", "金额"],
        "balance": ["账户余额", "余额", "交易余额"],
        "own_name": ["本人户主信息", "本人户名", "户名"],
        "peer_name": ["对方户主信息", "对方户名", "对手户名"],
        "method": ["交易方式", "交易类型"],
        "summary": ["摘要", "备注", "用途"],
        "place": ["交易地点", "交易网点"],
        "own_bank": ["本人卡号归属行"],
        "peer_bank": ["对方卡号归属行", "对方开户行"],
        "currency": ["币种"],
        "serial": ["交易流水号", "流水号"],
        "channel": ["交易渠道"],
    },
}
REQUIRED = {
    "calls": ["time", "own_id", "peer_id", "direction", "duration"],
    "funds": ["time", "own_id", "amount"],
}
# clean_batch reads these exact header names; other spellings are aliased onto them.
STANDARD = {
    "calls": {
        "time": "通话时间",
        "own_id": "用户号码",
        "peer_id": "对方号码",
        "direction": "呼叫类型",
        "duration": "通话时长",
        "own_name": "用户机主信息",
        "peer_name": "对方机主信息",
    },
    "funds": {
        "time": "交易时间",
        "own_id": "本人卡号",
        "peer_id": "对方卡号",
        "direction": "存取类型",
        "amount": "交易金额",
        "own_name": "本人户主信息",
        "peer_name": "对方户主信息",
        "currency": "币种",
    },
}
DIRECTION_WORDS = {
    "主叫": "out",
    "被叫": "in",
    "转入": "in",
    "转出": "out",
    "收入": "in",
    "支出": "out",
    "贷": "in",
    "借": "out",
}
CATEGORY_RULES = [
    ("现金存入", r"ATM存|现金存|存现|存款"),
    ("现金支取", r"取现|取款|ATM支取|支取现金|ATM取"),
    ("费用利息", r"手续费|年费|管理费|结息|利息|短信费"),
    ("消费", r"消费|POS|快捷支付"),
]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def owner_label(path):
    """File label used to group a person, e.g. "沈海辰(AA).xlsx" -> "沈海辰". Identity is not verified."""
    return re.split(r"[（(]", Path(path).stem)[0].strip() or Path(path).stem


def signature(headers):
    return hashlib.sha1("|".join(h for h in headers if h).encode("utf-8")).hexdigest()[:16]


def guess_kind(headers, path=None):
    hs = set(headers)
    if hs & {"通话时间", "呼叫类型", "通话时长", "对方号码", "用户基站"}:
        return "calls"
    if hs & {"交易时间", "交易金额", "本人卡号", "对方卡号"}:
        return "funds"
    if path is not None:
        return "calls" if "话单" in str(path) else "funds"
    return "funds"


def guess_mapping(kind, headers):
    mapping = {}
    for field, names in FIELDS[kind].items():
        found = next((h for n in names for h in headers if h.strip().lower() == n.lower()), None)
        if found:
            mapping[field] = found
    return mapping


def cell_value(c):
    v = c.value
    if isinstance(v, datetime):
        return v.isoformat(" ")
    if isinstance(v, date):
        return v.isoformat()
    return v


def unique_headers(headers):
    """Keep every column: a repeated header becomes "备注#2", "备注#3"… instead of overwriting the first."""
    seen, out = {}, []
    for h in headers:
        if h:
            seen[h] = seen.get(h, 0) + 1
            h = h if seen[h] == 1 else f"{h}#{seen[h]}"
        out.append(h)
    return out


def duplicate_headers(headers):
    return sorted({h for h in headers if h and headers.count(h) > 1})


def read_rows(path):
    """Yield (sheet, row_number, raw) with raw = {header: {value, cell, type}}; empty rows skipped."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        for ws in wb:
            it = ws.iter_rows()
            headers = unique_headers(
                [str(c.value).strip() if c.value is not None else "" for c in next(it, [])]
            )
            for rn, cells in enumerate(it, 2):
                if not any(c.value is not None and str(c.value).strip() for c in cells):
                    continue
                raw = {
                    h: {"value": cell_value(c), "cell": f"{get_column_letter(ci)}{rn}", "type": c.data_type}
                    for ci, (h, c) in enumerate(zip(headers, cells), 1)
                    if h
                }
                yield ws.title, rn, raw
    finally:
        wb.close()


def read_headers(path):
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        ws = wb.worksheets[0]
        row = next(ws.iter_rows(max_row=1, values_only=True), ())
        return [str(v).strip() if v is not None else "" for v in row]
    finally:
        wb.close()


# ---------------------------------------------------------------- templates


def load_templates(path=TEMPLATE_FILE):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("templates", [])
    except FileNotFoundError:
        return []


def save_templates(templates, path=TEMPLATE_FILE):
    Path(path).write_text(
        json.dumps({"version": 1, "templates": templates}, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def find_template(templates, sig):
    return next((t for t in templates if t.get("signature") == sig), None)


def has_negative_amounts(path, header, limit=400):
    if not header:
        return False
    for n, (_, _, raw) in enumerate(read_rows(path)):
        v = str((raw.get(header) or {}).get("value") or "").strip()
        if v.startswith("-"):
            return True
        if n > limit:
            break
    return False


def inspect(path, templates=None):
    """Describe a file before import: type, mapping, template and suggested rules."""
    path = Path(path)
    original = read_headers(path)
    headers = unique_headers(original)
    sig = signature(headers)
    template = find_template(templates if templates is not None else load_templates(), sig)
    kind = template["kind"] if template else guess_kind(headers, path)
    mapping = dict(guess_mapping(kind, headers))
    if template:
        mapping.update(template.get("mapping", {}))
    rule = template.get("direction_rule", "column") if template else "column"
    suggestion = ""
    if kind == "funds" and "direction" not in mapping and has_negative_amounts(path, mapping.get("amount")):
        suggestion = "amount_sign"
    missing = [f for f in REQUIRED[kind] if f not in mapping]
    if kind == "funds" and "direction" not in mapping and rule != "amount_sign":
        missing.append("direction")
    return dict(
        path=str(path),
        name=path.name,
        sha256=sha256(path),
        headers=headers,
        signature=sig,
        kind=kind,
        mapping=mapping,
        direction_rule=rule,
        suggested_rule=suggestion,
        template=template.get("name") if template else "",
        owner=owner_label(path),
        missing=missing,
        duplicates=duplicate_headers(original),
    )


# ---------------------------------------------------------------- import


def alias_raw(raw, kind, mapping):
    """Expose mapped columns under the standard header names clean_batch understands.

    The original header is kept in the cell dict so provenance stays exact."""
    out = dict(raw)
    for field, standard in STANDARD[kind].items():
        header = mapping.get(field)
        if header and header != standard and header in raw and standard not in raw:
            out[standard] = dict(raw[header], header=header)
    return out


def text(raw, header):
    if not header or header not in raw or raw[header]["value"] is None:
        return ""
    return str(raw[header]["value"]).strip()


def damaged_prefix(value):
    """Significant digits of an identifier Excel stored as a float (e.g. 6.21754643562343e+18)."""
    m = re.fullmatch(r"(\d)\.(\d+)[eE]\+?(\d+)", value or "")
    if not m:
        return ""
    return m[1] + m[2]


def category_of(method, summary):
    s = f"{method} {summary}"
    for name, pattern in CATEGORY_RULES:
        if re.search(pattern, s, re.I):
            return name
    return "对手缺失"


def enrich(record, kind, mapping, rule="column"):
    """Add canonical extra fields from the raw row and apply explicit template rules in place."""
    raw = record["raw"]
    g = lambda f: text(raw, mapping.get(f))  # noqa: E731
    record.setdefault("notes", [])
    record["mapping"] = dict(mapping)  # kept so later steps (cleaning export) use the confirmed columns
    record["own_name"] = g("own_name")
    record["own_id_prefix"] = damaged_prefix(record.get("owner_id", ""))
    record["peer_id_prefix"] = damaged_prefix(record.get("peer_id", ""))
    if kind == "calls":
        record.update(
            lac=g("lac"),
            cell=g("cell"),
            imei=g("imei"),
            place=g("place"),
            service=g("service"),
            own_home=g("own_home"),
            peer_home=g("peer_home"),
        )
    else:
        bal = g("balance").replace(",", "")
        try:
            balance = format(Decimal(bal), ".2f") if bal else None
        except InvalidOperation:
            balance = None
        record.update(
            balance=balance,
            method=g("method"),
            summary=g("summary"),
            place=g("place"),
            serial=g("serial"),
            channel=g("channel"),
            peer_bank=g("peer_bank"),
            own_bank=g("own_bank"),
        )
        if rule == "amount_sign" and record["direction"] == "unknown" and record.get("amount"):
            amount = Decimal(record["amount"])
            record["direction"] = "out" if amount < 0 else "in"
            record["raw_direction"] = "转出（按金额符号）" if amount < 0 else "转入（按金额符号）"
            record["amount"] = format(abs(amount), ".2f")
            record["issues"] = [i for i in record["issues"] if i not in ("方向无法识别", "负金额待核")]
            record["notes"].append("方向按导入模板规则由金额符号推定")
        record["category"] = "" if record.get("peer_id") else category_of(record["method"], record["summary"])
    return record


def build_records(cleaned, originals, owners, kinds, mappings, rules):
    records = []
    for r in cleaned["records"]:
        raw = originals[r["group_id"]]
        mapping = mappings[r["group_id"]]
        g = lambda f: text(raw, mapping.get(f))  # noqa: E731
        rec = {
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
        rec.update(
            owner=owners[r["group_id"]],
            owner_id=g("own_id"),
            peer_id=g("peer_id"),
            peer_name=g("peer_name"),
            direction=DIRECTION_WORDS.get(r["direction"], "unknown"),
            raw_direction=r["direction"],
            raw=raw,
        )
        records.append(enrich(rec, kinds[r["group_id"]], mapping, rules[r["group_id"]]))
    return records


def import_files(inspections, start_index=0):
    """Import inspected files. Returns (records, files) where files maps path -> metadata."""
    groups, files, owners, originals, kinds, mappings, rules = [], {}, {}, {}, {}, {}, {}
    for fi, info in enumerate(inspections, start_index):
        path = Path(info["path"])
        digest = sha256(path)
        files[str(path)] = dict(
            sha256=digest,
            kind=info["kind"],
            owner=info["owner"],
            name=path.name,
            template=info.get("template", ""),
            direction_rule=info.get("direction_rule", "column"),
            imported_at=datetime.now().isoformat(timespec="seconds"),
        )
        for sheet, rn, raw in read_rows(path):
            gid = f"{fi}-{sheet}-{rn}"
            owners[gid], originals[gid] = info["owner"], raw
            kinds[gid], mappings[gid], rules[gid] = (
                info["kind"],
                info["mapping"],
                info.get("direction_rule", "column"),
            )
            aliased = alias_raw(raw, info["kind"], info["mapping"])
            groups.append(
                dict(
                    id=gid,
                    kind=info["kind"],
                    sources=[
                        dict(file=path.name, path=str(path), sha256=digest, sheet=sheet, row=rn, raw=aliased)
                    ],
                )
            )
    cleaned = clean_batch({"groups": groups, "files": {p: f["sha256"] for p, f in files.items()}})
    for f in files.values():
        f["rows"] = 0
    records = build_records(cleaned, originals, owners, kinds, mappings, rules)
    for r in records:
        files[r["path"]]["rows"] += 1
    return records, files


def enrich_cached(records, templates=None):
    """Enrich records loaded from chart_data.json (bundled cache) with templates and extra fields."""
    templates = load_templates() if templates is None else templates
    for r in records:
        headers = list(r["raw"].keys())
        t = find_template(templates, signature(headers))
        mapping = guess_mapping(r["kind"], headers)
        if t:
            mapping.update(t.get("mapping", {}))
        r.setdefault("issues", [])
        enrich(r, r["kind"], mapping, t.get("direction_rule", "column") if t else "column")
    return records


TEMPLATE_RESOLVED = ("方向无法识别", "负金额待核")


def mapping_of(record, templates):
    """The column mapping a record was imported with; older workspaces fall back to headers + templates."""
    if record.get("mapping"):
        return record["mapping"]
    headers = list(record["raw"].keys())
    mapping = guess_mapping(record["kind"], headers)
    t = find_template(templates, signature(headers))
    if t:
        mapping.update(t.get("mapping", {}))
    return mapping


def cleaning_result(records):
    """Full cleaning result for export: ``clean_batch`` on the original rows, then the confirmed
    import-template rules, so the exported sheets match what the analysis pages use.

    For rows whose direction comes from the amount sign, the sign becomes the direction, the amount
    becomes positive and payer/payee are filled; both steps are written to the change log."""
    templates = load_templates()
    groups = [
        dict(
            id=r["id"].replace(":", "-"),
            kind=r["kind"],
            sources=[
                dict(
                    file=r["file"],
                    path=r["path"],
                    sha256=r["sha256"],
                    sheet=r["sheet"],
                    row=r["row"],
                    raw=alias_raw(r["raw"], r["kind"], mapping_of(r, templates)),
                )
            ],
        )
        for r in records
    ]
    result = clean_batch(dict(groups=groups, files={r["path"]: r["sha256"] for r in records}))
    by_src = {(r["path"], r["sheet"], r["row"]): r for r in records}
    rule = "导入模板：无方向列，按金额符号确定方向（负数＝转出），金额记为绝对值"
    for c in result["records"]:
        src = by_src.get((c["path"], c["sheet"], c["row"]))
        if not src or not any("金额符号" in n for n in src.get("notes", [])):
            continue
        own, peer = src.get("owner_id", ""), src.get("peer_id", "")
        own_name, peer_name = src.get("own_name", ""), src.get("peer_name", "")
        outgoing = src["direction"] == "out"
        log = dict(record_id=c["id"], file=c["file"], sheet=c["sheet"], row=c["row"], rule=rule)
        result["changes"].append(
            dict(log, cell="", field="方向", before="（无方向列）", after=src["raw_direction"])
        )
        if c["amount"] != src["amount"]:
            cell = c["raw"].get("交易金额", {}).get("cell", "")
            result["changes"].append(
                dict(log, cell=cell, field="交易金额", before=c["amount"], after=src["amount"])
            )
        c.update(
            direction=src["raw_direction"],
            amount=src["amount"],
            from_id=own if outgoing else peer,
            to_id=peer if outgoing else own,
            from_name=own_name if outgoing else peer_name,
            to_name=peer_name if outgoing else own_name,
        )
        c["issues"] = [i for i in c["issues"] if i not in TEMPLATE_RESOLVED]
        result["issues"] = [
            i for i in result["issues"] if not (i["record_id"] == c["id"] and i["issue"] in TEMPLATE_RESOLVED)
        ]
        c["status"] = "待核对" if c["issues"] else "已规范化"
    changed = {x["record_id"] for x in result["changes"]}
    result["summary"].update(
        changed_records=len(changed),
        issue_records=sum(bool(c["issues"]) for c in result["records"]),
        changes=len(result["changes"]),
        issues=len(result["issues"]),
    )
    return result
