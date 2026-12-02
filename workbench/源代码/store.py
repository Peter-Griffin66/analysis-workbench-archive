"""SQLite workspace: imported records survive restarts and scale past what a JSON cache can hold.

The database lives in <bundle>/工作区/workbench.sqlite (or the per-user data folder when the bundle
folder is read-only). Source workbooks are never written.
"""

import json
import sqlite3
from pathlib import Path

from app_paths import writable_dir

DEFAULT_DB = None  # resolved when the store is opened, see default_db()


def default_db():
    return writable_dir("工作区") / "workbench.sqlite"


SCHEMA_VERSION = "2"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, name TEXT, sha256 TEXT, kind TEXT, owner TEXT,
  template TEXT, direction_rule TEXT, rows INTEGER, imported_at TEXT);
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, path TEXT, kind TEXT, owner TEXT, time TEXT,
  direction TEXT, owner_id TEXT, peer_id TEXT, amount TEXT, currency TEXT, duration INTEGER, data TEXT);
CREATE INDEX IF NOT EXISTS records_scope ON records(owner, kind, time);
CREATE INDEX IF NOT EXISTS records_peer ON records(peer_id);
CREATE INDEX IF NOT EXISTS records_path ON records(path);
"""


class Store:
    def __init__(self, path=DEFAULT_DB):
        self.path = Path(path) if path else default_db()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path))
        self.db.executescript(SCHEMA)
        if self.meta("schema") not in (None, SCHEMA_VERSION):
            self.clear()
        self.set_meta("schema", SCHEMA_VERSION)

    def close(self):
        self.db.close()

    def meta(self, key, default=None):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_meta(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, value))
        self.db.commit()

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM records")
            self.db.execute("DELETE FROM files")
            self.db.execute("DELETE FROM meta WHERE key<>'schema'")

    def is_empty(self):
        return self.db.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 0

    def put(self, records, files):
        """Insert files and their records; a re-imported file replaces its previous rows."""
        with self.db:
            for path, f in files.items():
                self.db.execute("DELETE FROM records WHERE path=?", (path,))
                self.db.execute(
                    "INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        path,
                        f.get("name", Path(path).name),
                        f.get("sha256", ""),
                        f.get("kind", ""),
                        f.get("owner", ""),
                        f.get("template", ""),
                        f.get("direction_rule", "column"),
                        f.get("rows", 0),
                        f.get("imported_at", ""),
                    ),
                )
            self.db.executemany(
                "INSERT OR REPLACE INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                [
                    (
                        r["id"],
                        r["path"],
                        r["kind"],
                        r["owner"],
                        r["time"],
                        r["direction"],
                        r.get("owner_id", ""),
                        r.get("peer_id", ""),
                        r.get("amount"),
                        r.get("currency", ""),
                        r.get("duration"),
                        json.dumps(r, ensure_ascii=False),
                    )
                    for r in records
                ],
            )

    def remove_file(self, path):
        with self.db:
            self.db.execute("DELETE FROM records WHERE path=?", (str(path),))
            self.db.execute("DELETE FROM files WHERE path=?", (str(path),))

    def files(self):
        cols = [
            "path",
            "name",
            "sha256",
            "kind",
            "owner",
            "template",
            "direction_rule",
            "rows",
            "imported_at",
        ]
        return {row[0]: dict(zip(cols, row)) for row in self.db.execute("SELECT * FROM files ORDER BY path")}

    def records(self):
        return [json.loads(row[0]) for row in self.db.execute("SELECT data FROM records ORDER BY time, id")]

    def count(self, **where):
        sql = "SELECT COUNT(*) FROM records" + (
            " WHERE " + " AND ".join(f"{k}=?" for k in where) if where else ""
        )
        return self.db.execute(sql, tuple(where.values())).fetchone()[0]
