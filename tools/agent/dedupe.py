"""Duplicate detection: name+size, and a stdlib blake2b sample fingerprint."""
import hashlib
import os
from pathlib import Path

from .common import now_iso

CHUNK = 1024 * 1024  # 1 MiB from head and tail


def fingerprint(path, chunk=CHUNK) -> str:
    """Sample fingerprint: size + first 1 MiB + last 1 MiB (blake2b)."""
    p = Path(path)
    try:
        size = p.stat().st_size
    except OSError:
        return ""
    h = hashlib.blake2b(digest_size=16)
    h.update(str(size).encode("ascii"))
    try:
        with open(p, "rb") as f:
            h.update(f.read(chunk))
            if size > chunk:
                f.seek(max(0, size - chunk))
                h.update(f.read(chunk))
    except OSError:
        return ""
    return h.hexdigest()


def find_duplicate(db, filename: str, size: int, fp: str = ""):
    """Return an existing items row (dict-like) that matches this file, else None."""
    if fp:
        row = db.execute("SELECT * FROM items WHERE fingerprint=? LIMIT 1", (fp,)).fetchone()
        if row:
            return row
    row = db.execute(
        "SELECT * FROM items WHERE filename=? AND size=? LIMIT 1", (filename, size)
    ).fetchone()
    return row


def ensure_fingerprint(db, item_id: int, full_path, dry_run=False) -> str:
    row = db.execute("SELECT fingerprint FROM items WHERE id=?", (item_id,)).fetchone()
    if row and row["fingerprint"]:
        return row["fingerprint"]
    fp = fingerprint(full_path) if full_path and Path(full_path).exists() else ""
    if fp and not dry_run:
        db.execute("UPDATE items SET fingerprint=?, updated_at=? WHERE id=?", (fp, now_iso(), item_id))
    return fp


def dedupe_paths(paths, base=None):
    """Dedupe a list of file paths by fingerprint; returns (unique, skipped_dupes)."""
    seen = {}
    unique, dupes = [], []
    for p in paths:
        fp = fingerprint(p)
        key = fp or f"nosize:{os.path.basename(str(p))}:{os.path.getsize(p) if os.path.exists(p) else 0}"
        if key in seen:
            dupes.append((str(p), seen[key]))
            continue
        seen[key] = str(p)
        unique.append(p)
    return unique, dupes
