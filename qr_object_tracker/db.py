"""SQLite storage for scanned objects."""
import csv
import json
import sqlite3
from datetime import datetime

DB_PATH = "scans.db"


def _conn(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path=DB_PATH):
    with _conn(path) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS objects (
            object_id  TEXT PRIMARY KEY,
            name       TEXT,
            category   TEXT,
            location   TEXT,
            extra      TEXT,          -- any other JSON fields
            first_seen TEXT,
            last_seen  TEXT,
            scan_count INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS scans (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            object_id  TEXT,
            raw        TEXT,
            scanned_at TEXT
        );
        """)


def log_scan(data: dict, raw: str, path=DB_PATH):
    """Insert/update the object and add a scan event. Returns scan_count."""
    now = datetime.now().isoformat(timespec="seconds")
    oid = str(data.get("id", raw))
    known = {"id", "name", "category", "location"}
    extra = {k: v for k, v in data.items() if k not in known}
    with _conn(path) as c:
        row = c.execute("SELECT scan_count FROM objects WHERE object_id=?", (oid,)).fetchone()
        if row:
            c.execute("""UPDATE objects SET name=COALESCE(?,name), category=COALESCE(?,category),
                         location=COALESCE(?,location), extra=?, last_seen=?, scan_count=scan_count+1
                         WHERE object_id=?""",
                      (data.get("name"), data.get("category"), data.get("location"),
                       json.dumps(extra), now, oid))
            count = row["scan_count"] + 1
        else:
            c.execute("""INSERT INTO objects VALUES (?,?,?,?,?,?,?,1)""",
                      (oid, data.get("name"), data.get("category"), data.get("location"),
                       json.dumps(extra), now, now))
            count = 1
        c.execute("INSERT INTO scans (object_id, raw, scanned_at) VALUES (?,?,?)", (oid, raw, now))
    return count


def export_csv(table="objects", out=None, path=DB_PATH):
    out = out or f"{table}_export.csv"
    with _conn(path) as c:
        rows = c.execute(f"SELECT * FROM {table}").fetchall()
        headers = rows[0].keys() if rows else []
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if rows:
            w.writerow(headers)
            w.writerows([tuple(r) for r in rows])
    return out, len(rows)


def total_objects(path=DB_PATH):
    with _conn(path) as c:
        return c.execute("SELECT COUNT(*) FROM objects").fetchone()[0]


def recent_scans(limit=200, path=DB_PATH):
    """Scan log (newest first) joined with object details."""
    with _conn(path) as c:
        rows = c.execute("""
            SELECT s.id, s.scanned_at, s.object_id,
                   o.name, o.category, o.location
            FROM scans s LEFT JOIN objects o ON o.object_id = s.object_id
            ORDER BY s.id DESC LIMIT ?""", (limit,)).fetchall()
    return [dict(r) for r in rows]


def total_scans(path=DB_PATH):
    with _conn(path) as c:
        return c.execute("SELECT COUNT(*) FROM scans").fetchone()[0]


def table_as_csv(table, path=DB_PATH):
    """Return a table as CSV text (no temp file needed)."""
    import io
    assert table in ("objects", "scans")
    with _conn(path) as c:
        rows = c.execute(f"SELECT * FROM {table}").fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    if rows:
        w.writerow(rows[0].keys())
        w.writerows([tuple(r) for r in rows])
    return buf.getvalue()
