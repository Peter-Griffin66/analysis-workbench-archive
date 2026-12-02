"""The loaded case: records + people + matched events, with simple scoped queries.

First start: records come from the bundled ``chart_data.json`` cache (or the sample workbooks) and
are stored in SQLite. Later starts read SQLite. Files added in the import page are appended there.
"""

from collections import Counter

from app_paths import ROOT, load_data
from entities import Entities
from importer import enrich_cached, import_files, load_templates
from matching import MatchSettings, build_events
from store import DEFAULT_DB, Store


class Workspace:
    def __init__(self, db_path=DEFAULT_DB, settings=None):
        self.store = Store(db_path)
        self.settings = settings or MatchSettings()
        if self.store.is_empty():
            self.load_sample()
        self.reload()

    # ------------------------------------------------------------ loading
    def load_sample(self):
        """Seed the workspace with the bundled sample (13 workbooks, 4,226 rows)."""
        path = ROOT / "chart_data.json"
        if path.exists():
            data = load_data("chart_data.json")
            records = enrich_cached(data["records"], load_templates())
            files = {}
            for r in records:
                f = files.setdefault(
                    r["path"],
                    dict(
                        name=r["file"],
                        sha256=r["sha256"],
                        kind=r["kind"],
                        owner=r["owner"],
                        rows=0,
                        template="",
                        direction_rule="column",
                        imported_at=data.get("created_at", ""),
                    ),
                )
                f["rows"] += 1
                if any("金额符号" in n for n in r.get("notes", [])):
                    f["direction_rule"] = "amount_sign"
        else:
            from importer import inspect

            sources = sorted((ROOT / "测试数据").rglob("*.xlsx"))
            records, files = import_files([inspect(p) for p in sources])
        self.store.put(records, files)
        self.store.set_meta("origin", "随包示例数据")

    def next_file_index(self):
        """First file index not used by any stored record id ("<index>-<sheet>-<row>:<n>").

        Never derived from the current file count: after a file is removed that would reuse an index
        still held by a later file and overwrite its records."""
        used = [int(r["id"].split("-", 1)[0]) for r in self.records if r["id"].split("-", 1)[0].isdigit()]
        return max([999] + used) + 1

    def import_inspections(self, inspections):
        records, files = import_files(inspections, start_index=self.next_file_index())
        self.store.put(records, files)
        self.reload()
        return len(records)

    def remove_file(self, path):
        self.store.remove_file(path)
        self.reload()

    def reset_to_sample(self):
        self.store.clear()
        self.load_sample()
        self.reload()

    def reload(self):
        self.records = self.store.records()
        self.files = self.store.files()
        self.by_id = {r["id"]: r for r in self.records}
        self.entities = Entities(self.records)
        self.events = build_events(self.records, self.entities, self.settings)
        self.event_by_id = {e["id"]: e for e in self.events}
        self.event_of_record = {rid: e["id"] for e in self.events for rid in e["records"]}
        self.people = sorted(self.entities.persons)

    # ------------------------------------------------------------ queries
    def date_span(self):
        times = [r["time"] for r in self.records if r["time"]]
        return (min(times)[:10], max(times)[:10]) if times else ("2016-01-01", "2016-12-31")

    def query_events(self, person=None, kinds=("calls", "funds"), start="", end=""):
        """Events touching ``person`` (or all), of the given kinds, with start <= time < end (dates inclusive)."""
        key = "p:" + person if person else None
        end_key = end + " 23:59:59" if len(end) == 10 else end
        out = []
        for e in self.events:
            if e["kind"] not in kinds:
                continue
            if key and key not in (e["src"], e["dst"]):
                continue
            if start and e["end_time"] < start:
                continue
            if end_key and e["time"] > end_key:
                continue
            out.append(e)
        return out

    def query_records(self, person=None, kinds=("calls", "funds"), start="", end=""):
        end_key = end + " 23:59:59" if len(end) == 10 else end
        return [
            r
            for r in self.records
            if r["kind"] in kinds
            and (not person or r["owner"] == person)
            and r["time"]
            and (not start or r["time"] >= start)
            and (not end_key or r["time"] <= end_key)
        ]

    def records_of(self, event):
        return [self.by_id[i] for i in event["records"]]

    def summary(self):
        kinds = Counter(r["kind"] for r in self.records)
        status = Counter(e["status"].split("（")[0] for e in self.events)
        issues = Counter(i for r in self.records for i in r["issues"])
        return dict(
            files=len(self.files),
            records=len(self.records),
            calls=kinds.get("calls", 0),
            funds=kinds.get("funds", 0),
            people=len(self.people),
            events=len(self.events),
            matched=sum(len(e["records"]) == 2 for e in self.events),
            status=dict(status),
            issues=dict(issues),
            issue_records=sum(bool(r["issues"]) for r in self.records),
            span=self.date_span(),
        )

    def label(self, key):
        return self.entities.label(key)
