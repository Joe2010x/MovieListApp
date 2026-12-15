"""Scan NAS Movie shares into the SQLite catalogue (idempotent upsert by rel_path)."""
import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section TEXT NOT NULL,
    category TEXT DEFAULT '',
    rel_path TEXT NOT NULL UNIQUE,
    filename TEXT,
    folder_path TEXT,
    size INTEGER DEFAULT 0,
    parsed_title TEXT,
    parsed_year INTEGER,
    code TEXT,
    meta_status TEXT DEFAULT 'pending',
    match_score REAL,
    matched_by TEXT,
    tmdb_id INTEGER,
    title TEXT,
    original_title TEXT,
    year INTEGER,
    release_date TEXT,
    rating REAL,
    votes INTEGER,
    runtime INTEGER,
    genres TEXT,
    language TEXT,
    country TEXT,
    overview TEXT,
    director TEXT,
    cast_json TEXT,
    poster TEXT,
    backdrop TEXT,
    code_cover TEXT,
    added_at TEXT,
    searched_at TEXT,
    updated_at TEXT,
    tags TEXT DEFAULT '[]',
    watched INTEGER DEFAULT 0,
    note TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_items_section ON items(section);
CREATE INDEX IF NOT EXISTS idx_items_status ON items(meta_status);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
"""


def conn():
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(C.DB_PATH)
    db.executescript(SCHEMA)
    return db


def scan(db):
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    seen = set()
    added = 0
    for section, root_name in C.SECTION_ROOTS.items():
        root = (C.NAS_ROOT / root_name) if str(C.NAS_ROOT) not in ("", ".") else Path(root_name)
        if not root.exists():
            print(section, "skip missing root", root, flush=True)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in C.SKIP_DIR_NAMES]
            for fn in filenames:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in C.VIDEO_EXTS:
                    continue
                full = Path(dirpath) / fn
                try:
                    size = full.stat().st_size
                except OSError:
                    size = 0
                if size < 20 * 1024 * 1024:      # sample/teaser/junk
                    continue
                rel = full.relative_to(C.NAS_ROOT).as_posix()
                seen.add(rel)
                cur = db.execute(
                    "INSERT INTO items (section, rel_path, filename, folder_path, size, added_at) "
                    "VALUES (?,?,?,?,?,?) ON CONFLICT(rel_path) DO UPDATE SET size=excluded.size",
                    (section, rel, fn, Path(dirpath).relative_to(C.NAS_ROOT).as_posix(), size, now),
                )
                added += cur.rowcount
        print(section, "scanned", root, flush=True)
    # drop rows whose files disappeared
    rows = db.execute("SELECT id, rel_path FROM items").fetchall()
    gone = 0
    for i, rel in rows:
        if rel not in seen:
            db.execute("DELETE FROM items WHERE id=?", (i,))
            gone += 1
    db.commit()
    print("rows:", len(seen), "removed:", gone)
    for r in db.execute("SELECT section, COUNT(*), ROUND(SUM(size)/1e9,1) FROM items GROUP BY section"):
        print(r)


if __name__ == "__main__":
    db = conn()
    scan(db)
    db.close()
