"""SQLite helpers: base catalogue schema (from scan.py) + agent tables."""
import json
import sqlite3
import sys
from pathlib import Path

from .common import C, now_iso

# Reuse the items table definition from the scanner script.
from scan import SCHEMA as ITEMS_SCHEMA  # noqa: E402

AGENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT, finished_at TEXT, mode TEXT, summary TEXT
);
CREATE TABLE IF NOT EXISTS agent_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT, status TEXT DEFAULT 'pending',
    item_id INTEGER, src_path TEXT, dst_path TEXT,
    payload TEXT, error TEXT, attempts INTEGER DEFAULT 0,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS agent_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT, level TEXT, event TEXT, item_id INTEGER, message TEXT
);
"""

NEW_ITEM_COLS = [
    ("fingerprint", "TEXT"),
    ("trailer_url", "TEXT"),
    ("sub_paths", "TEXT"),
    ("match_source", "TEXT"),
    ("meta_candidates", "TEXT"),
    # probe_media.py columns (playback compatibility)
    ("probe_container", "TEXT"), ("probe_vcodec", "TEXT"), ("probe_acodec", "TEXT"),
    ("probe_pix_fmt", "TEXT"), ("probe_w", "INTEGER"), ("probe_h", "INTEGER"),
    ("probe_dur", "REAL"), ("probe_subs", "INTEGER"), ("play_flags", "TEXT"),
    ("play_note", "TEXT"), ("probed_at", "TEXT"),
]


def connect(db_path=None):
    path = Path(db_path) if db_path else Path(C.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    return db


def init(db):
    db.executescript(ITEMS_SCHEMA)
    db.executescript(AGENT_SCHEMA)
    have = {r[1] for r in db.execute("PRAGMA table_info(items)")}
    for name, typ in NEW_ITEM_COLS:
        if name not in have:
            db.execute(f"ALTER TABLE items ADD COLUMN {name} {typ}")
    db.commit()
    return db


def log(db, level, event, message="", item_id=None):
    db.execute(
        "INSERT INTO agent_log (ts, level, event, item_id, message) VALUES (?,?,?,?,?)",
        (now_iso(), level, event, item_id, message),
    )


def start_run(db, mode):
    cur = db.execute("INSERT INTO agent_runs (started_at, mode) VALUES (?,?)", (now_iso(), mode))
    db.commit()
    return cur.lastrowid


def finish_run(db, run_id, summary):
    db.execute("UPDATE agent_runs SET finished_at=?, summary=? WHERE id=?",
               (now_iso(), summary, run_id))
    db.commit()


def upsert_task(db, kind, status, item_id=None, src_path="", dst_path="", payload=None, error=""):
    payload_json = json.dumps(payload or {}, ensure_ascii=False)
    row = db.execute(
        "SELECT id FROM agent_tasks WHERE kind=? AND COALESCE(src_path,'')=? AND COALESCE(item_id,0)=COALESCE(?,0) "
        "AND status IN ('pending','needs_review') ORDER BY id DESC LIMIT 1",
        (kind, src_path or "", item_id),
    ).fetchone()
    if row:
        db.execute(
            "UPDATE agent_tasks SET status=?, payload=?, error=?, updated_at=? WHERE id=?",
            (status, payload_json, error, now_iso(), row["id"]),
        )
        return row["id"]
    cur = db.execute(
        "INSERT INTO agent_tasks (kind, status, item_id, src_path, dst_path, payload, error, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (kind, status, item_id, src_path, dst_path, payload_json, error, now_iso(), now_iso()),
    )
    return cur.lastrowid


def get_kv(db, key, default=None):
    row = db.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["v"])
    except Exception:  # noqa: BLE001
        return default


def set_kv(db, key, value):
    db.execute("INSERT INTO kv (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
               (key, json.dumps(value, ensure_ascii=False)))
