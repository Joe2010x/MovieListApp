"""Move / copy / hardlink finished downloads into the library, with rollback."""
import json
import os
import shutil
import time
from pathlib import Path

from . import classify, dedupe, enrich
from .common import C, now_iso
from .db import log, upsert_task


def unique_dest(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    for i in range(2, 1000):
        cand = dest.with_name(f"{stem} ({i}){suffix}")
        if not cand.exists():
            return cand
    raise FileExistsError(str(dest))


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except Exception:  # noqa: BLE001
        return False


def apply_transfer(src: Path, dest: Path, library_root: Path, mode="move", dry_run=True):
    """Transfer one file. Returns a dict describing the action (and rollback info)."""
    entry = {"src": str(src), "dst": str(dest), "mode": mode, "dry_run": bool(dry_run)}
    if not _inside(dest, library_root):
        entry.update({"ok": False, "error": "destination outside library root"})
        return entry
    try:
        st = src.stat()
    except OSError as exc:
        entry.update({"ok": False, "error": f"source unreadable: {exc}"})
        return entry
    entry["size"] = st.st_size
    entry["mtime"] = int(st.st_mtime)
    if dry_run:
        entry["ok"] = True
        entry["planned"] = True
        return entry
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest = unique_dest(dest)
        entry["dst"] = str(dest)
        if mode == "link":
            os.link(src, dest)
            entry["transferred"] = "link"
        elif mode == "copy":
            shutil.copy2(src, dest)
            entry["transferred"] = "copy"
        else:
            shutil.move(str(src), str(dest))
            entry["transferred"] = "move"
        entry["ok"] = True
        return entry
    except Exception as exc:  # noqa: BLE001
        entry.update({"ok": False, "error": str(exc)})
        return entry


def write_rollback(data_dir: Path, entries):
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / f"rollback_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def rollback(entries, dry_run=False):
    """Undo move/copy/link operations in reverse order. Returns report list."""
    report = []
    for e in reversed(entries or []):
        src, dst, mode = Path(e.get("src", "")), Path(e.get("dst", "")), e.get("mode", "move")
        if not e.get("ok") or not dst.exists():
            report.append({"dst": str(dst), "status": "skip"})
            continue
        try:
            if dry_run:
                report.append({"dst": str(dst), "src": str(src), "status": "would-restore"})
                continue
            if mode == "move":
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(src))
                report.append({"dst": str(dst), "src": str(src), "status": "restored"})
            else:
                dst.unlink()
                report.append({"dst": str(dst), "status": "unlinked"})
        except Exception as exc:  # noqa: BLE001
            report.append({"dst": str(dst), "status": "error", "error": str(exc)})
    return report


def _copy_extras(src: Path, dest: Path, dry_run=True):
    """Move matching sidecar subtitles along with the video."""
    moved = []
    try:
        for f in src.parent.iterdir():
            if f.is_file() and f.suffix.lower() in C.SUBTITLE_EXTS and f.stem.startswith(src.stem):
                target = dest.parent / (dest.stem + f.suffix)
                if dry_run:
                    moved.append(str(target))
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(target))
                moved.append(str(target))
    except OSError:
        pass
    return moved

def import_files(db, files, library_root: Path, apply=False, mode="move",
                 opts=None, watch_root=None):
    """Classify + dedupe + organise a batch of finished files.

    Returns (transfers, skipped, review) lists. Dry-run unless apply=True.
    """
    library_root = Path(library_root)
    dry = not apply
    opts = opts or enrich.opts_with(dry_run=False, assets=True)
    transfers, skipped, review = [], [], []
    seen_fps = set()
    for f in files:
        src = Path(f)
        try:
            size = src.stat().st_size
        except OSError:
            skipped.append({"src": str(src), "reason": "gone"})
            continue
        fp = dedupe.fingerprint(src)
        if fp and fp in seen_fps:
            skipped.append({"src": str(src), "reason": "duplicate-in-batch", "fp": fp})
            continue
        if fp:
            seen_fps.add(fp)
        dup = dedupe.find_duplicate(db, src.name, size, fp)
        if dup:
            skipped.append({"src": str(src), "reason": "duplicate", "item_id": dup["id"]})
            continue
        if watch_root:
            try:
                rel_parts = src.relative_to(watch_root).parts[:-1]
            except Exception:  # noqa: BLE001
                rel_parts = ()
        else:
            rel_parts = ()
        info = classify.classify_file(src.name, rel_parts)
        rel_dest = classify.dest_rel(info, src.name)
        dest = library_root / rel_dest
        entry = apply_transfer(src, dest, library_root, mode=mode, dry_run=dry)
        entry.update({"rel_path": rel_dest, "filename": src.name, "section": info.get("section"),
                      "fingerprint": fp, "info": info, "src_path": str(src)})
        transfers.append(entry)
        if not entry.get("ok"):
            log(db, "error", "import", entry.get("error", ""), message=str(src))
            continue
        _copy_extras(src, Path(entry["dst"]), dry_run=dry)
        if dry:
            continue
        now = now_iso()
        cur = db.execute(
            "INSERT INTO items (section, rel_path, filename, folder_path, size, parsed_title, parsed_year, "
            "fingerprint, meta_status, added_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(rel_path) DO UPDATE SET size=excluded.size",
            (info.get("section"), rel_dest, src.name, str(Path(rel_dest).parent).replace("\\", "/"),
             entry.get("size", size), info.get("title") or "", info.get("year"), fp, "pending", now, now),
        )
        item_id = cur.lastrowid
        row = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if row:
            res = enrich.enrich_row(db, row, opts=opts)
            entry["enrich"] = res
            if res.get("status") == "unmatched":
                review.append({"src": str(src), "title": info.get("title")})
        upsert_task(db, "organize", "done", item_id=item_id, src_path=str(src),
                    dst_path=entry["dst"],
                    payload={"rel_path": rel_dest, "section": info.get("section")})
        db.commit()
    return transfers, skipped, review

