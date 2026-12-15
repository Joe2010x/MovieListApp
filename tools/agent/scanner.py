"""Scan configured library roots into the SQLite catalogue (idempotent)."""
import os
from pathlib import Path

from .classify import classify_file
from .common import C, now_iso

MIN_SIZE = 20 * 1024 * 1024  # ignore samples/teasers


def infer_section(root: Path):
    name = root.name
    for sec, folder in C.SECTION_ROOTS.items():
        if name == folder:
            return sec
    return None


def detect_roots(cli_roots=None):
    """Candidate scan roots: CLI > MOVIE_SCAN_ROOTS > NAS_ROOT children > mounted volumes."""
    roots = [Path(r) for r in (cli_roots or [])]
    if not roots:
        roots = list(C.SCAN_ROOTS)
    if not roots and C.NAS_ROOT and str(C.NAS_ROOT) not in ("", "."):
        for _, folder in C.SECTION_ROOTS.items():
            p = C.NAS_ROOT / folder
            if p.exists():
                roots.append(p)
    if not roots:
        for base in (Path("/Volumes"), Path("/mnt"), Path("/media")):
            if not base.exists():
                continue
            try:
                vols = list(base.iterdir())
            except OSError:
                continue
            for vol in vols:
                try:
                    if not vol.is_dir():
                        continue
                except OSError:
                    continue
                for _, folder in C.SECTION_ROOTS.items():
                    p = vol / folder
                    if p.exists():
                        roots.append(p)
    out, seen = [], set()
    for r in roots:
        rp = r.expanduser()
        if str(rp) in seen:
            continue
        seen.add(str(rp))
        out.append(rp)
    return out


def _prefix_for(root: Path, section):
    if section:
        return C.SECTION_ROOTS[section]
    return root.name or C.UNKNOWN_FOLDER


def scan_root(db, root: Path, dry_run=False, prune=False, min_size=MIN_SIZE):
    root = Path(root)
    stats = {"root": str(root), "section": infer_section(root), "seen": 0,
             "new": 0, "existing": 0, "skipped_size": 0, "removed": 0}
    if not root.exists():
        stats["error"] = "missing root"
        return stats
    section = infer_section(root) or "unknown"
    prefix = _prefix_for(root, infer_section(root))
    seen_rels = set()
    now = now_iso()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in C.SKIP_DIR_NAMES and not d.startswith(".")]
        rel_dir = Path(dirpath).relative_to(root)
        dir_parts = list(rel_dir.parts) if str(rel_dir) != "." else []
        for fn in filenames:
            if fn.startswith("._") or fn.startswith("."):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext not in C.VIDEO_EXTS:
                continue
            full = Path(dirpath) / fn
            try:
                size = full.stat().st_size
            except OSError:
                continue
            if size < min_size:
                stats["skipped_size"] += 1
                continue
            rel = prefix + "/" + "/".join(dir_parts + [fn])
            seen_rels.add(rel)
            stats["seen"] += 1
            row = db.execute("SELECT id, size FROM items WHERE rel_path=?", (rel,)).fetchone()
            if row:
                stats["existing"] += 1
                if not dry_run and row["size"] != size:
                    db.execute("UPDATE items SET size=?, updated_at=? WHERE id=?", (size, now, row["id"]))
                continue
            info = classify_file(fn, dir_parts)
            title = info.get("title") or ""
            year = info.get("year")
            stats["new"] += 1
            if dry_run:
                continue
            folder_path = "/".join([prefix] + dir_parts)
            db.execute(
                "INSERT INTO items (section, rel_path, filename, folder_path, size, parsed_title, parsed_year, "
                "meta_status, added_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(rel_path) DO UPDATE SET size=excluded.size",
                (section, rel, fn, folder_path, size, title, year, "pending", now, now),
            )
    if prune and not dry_run:
        rows = db.execute(
            "SELECT id, rel_path FROM items WHERE section=? AND rel_path LIKE ?",
            (section, prefix + "/%"),
        ).fetchall()
        for r in rows:
            if r["rel_path"] not in seen_rels:
                db.execute("DELETE FROM items WHERE id=?", (r["id"],))
                stats["removed"] += 1
    if not dry_run:
        db.commit()
    return stats


def scan_all(db, roots=None, dry_run=False, prune=False, min_size=MIN_SIZE):
    roots = detect_roots(roots)
    results = []
    for r in roots:
        results.append(scan_root(db, r, dry_run=dry_run, prune=prune, min_size=min_size))
    return results
