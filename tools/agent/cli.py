"""Command-line interface for the movie library agent.

Run as:  python3 tools/run_agent.py <command> ...   (or: cd tools && python3 -m agent ...)
"""
import argparse
import json
from pathlib import Path

from . import __version__, enrich, organize, pipeline, scanner
from .common import C
from .db import connect, init


def _open_db(args):
    db = connect(getattr(args, "db", None))
    init(db)
    return db


def _print_json(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def cmd_status(db):
    out = {"db": str(C.DB_PATH), "sections": {}, "status": {}, "play": {},
           "reviews": 0, "library_root": str(C.LIBRARY_ROOT)}
    for r in db.execute("SELECT section, COUNT(*) n FROM items GROUP BY section"):
        out["sections"][r["section"]] = r["n"]
    for r in db.execute("SELECT section, meta_status, COUNT(*) n FROM items GROUP BY section, meta_status"):
        out["status"][f"{r['section']}:{r['meta_status']}"] = r["n"]
    try:
        for r in db.execute("SELECT play_flags, COUNT(*) n FROM items "
                            "WHERE play_flags IS NOT NULL GROUP BY play_flags"):
            out["play"][r["play_flags"] or "unknown"] = r["n"]
    except Exception:  # noqa: BLE001
        pass
    out["reviews"] = db.execute(
        "SELECT COUNT(*) FROM agent_tasks WHERE kind='review' AND status='needs_review'").fetchone()[0]
    return out


def cmd_review(db, args):
    if args.accept:
        res = enrich.accept_review(db, args.accept)
        _print_json(res or {"error": "task not found"})
        return
    if args.reject:
        _print_json(enrich.reject_review(db, args.reject))
        return
    rows = enrich.list_reviews(db)
    if not rows:
        print("no items waiting for review")
        return
    for r in rows:
        payload = json.loads(r["payload"] or "{}")
        cand = payload.get("candidate") or {}
        print(f"#{r['id']} item={r['item_id']} parsed={payload.get('parsed_title')!r} "
              f"-> {cand.get('title')!r} ({cand.get('year')}) conf={cand.get('confidence')} "
              f"| {cand.get('reason', '')[:80]}")
    print(f"\n{len(rows)} pending. Use --accept ID / --reject ID")

def build_parser():
    ap = argparse.ArgumentParser(prog="agent", description="Movie library automation agent")
    ap.add_argument("--version", action="version", version="agent " + __version__)
    ap.add_argument("--db", help="path to library.sqlite (default: MOVIE_DATA_DIR/library.sqlite)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("roots", help="show scan roots that would be used")
    sub.add_parser("status", help="catalogue summary")

    p = sub.add_parser("scan", help="scan library roots into the catalogue")
    p.add_argument("--roots", nargs="*", help="override roots (default: env/NAS auto-detect)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--prune", action="store_true", help="remove rows whose files disappeared")

    p = sub.add_parser("enrich", help="fetch metadata/posters/subtitles/trailers")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--no-assets", action="store_true", help="do not download images")
    p.add_argument("--llm", action="store_true", help="optional LLM disambiguation (review queue)")
    p.add_argument("--opensub", action="store_true", help="optional OpenSubtitles lookup")
    p.add_argument("--probe", action="store_true", help="run ffprobe for playback flags")
    p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("watch", help="watch download folders and import finished files")
    p.add_argument("--once", action="store_true", help="poll a single time")
    p.add_argument("--apply", action="store_true", help="actually move/copy files (default: dry-run)")
    p.add_argument("--mode", choices=["move", "copy", "link"], default="move")
    p.add_argument("--interval", type=int, default=60, help="seconds between polls")
    p.add_argument("--cycles", type=int, default=0, help="stop after N cycles (0 = forever)")
    p.add_argument("--watch-dir", action="append", dest="watch_dirs", help="watch folder (repeatable)")
    p.add_argument("--library-root", help="destination library root (default: MOVIE_LIBRARY_ROOT)")
    p.add_argument("--no-assets", action="store_true")
    p.add_argument("--probe", action="store_true")

    p = sub.add_parser("import", help="one-shot import from watch folders (dry-run unless --apply)")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--mode", choices=["move", "copy", "link"], default="move")
    p.add_argument("--watch-dir", action="append", dest="watch_dirs")
    p.add_argument("--library-root")
    p.add_argument("--rollback", help="rollback JSON file produced by a previous --apply")
    p.add_argument("--no-assets", action="store_true")
    p.add_argument("--probe", action="store_true")

    p = sub.add_parser("build", help="rebuild site/data.js from the catalogue")
    p.add_argument("--sanitize", action="store_true")

    p = sub.add_parser("review", help="list / accept / reject LLM disambiguation candidates")
    p.add_argument("--list", action="store_true")
    p.add_argument("--accept", type=int)
    p.add_argument("--reject", type=int)

    p = sub.add_parser("run", help="scan + enrich + build in one go")
    p.add_argument("--roots", nargs="*")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--no-assets", action="store_true")
    p.add_argument("--sanitize", action="store_true")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == "roots":
        roots = scanner.detect_roots()
        print("library root:", C.LIBRARY_ROOT)
        for r in roots:
            print(" ", r)
        if not roots:
            print("  (none — set MOVIE_SCAN_ROOTS or MOVIE_NAS_ROOT)")
        return 0
    db = _open_db(args)
    try:
        if args.cmd == "status":
            _print_json(cmd_status(db))
        elif args.cmd == "review":
            cmd_review(db, args)
        elif args.cmd == "scan":
            pipeline.run_scan(db, roots=args.roots, dry_run=args.dry_run, prune=args.prune)
        elif args.cmd == "enrich":
            pipeline.run_enrich(db, limit=args.limit, assets=not args.no_assets,
                                use_llm=args.llm, opensub=args.opensub, probe=args.probe,
                                dry_run=args.dry_run)
        elif args.cmd == "watch":
            pipeline.run_watch(db, watch_dirs=args.watch_dirs, once=args.once, apply=args.apply,
                               mode=args.mode, interval=args.interval, cycles=args.cycles,
                               library_root=args.library_root, assets=not args.no_assets,
                               probe=args.probe)
        elif args.cmd == "import":
            if args.rollback:
                entries = json.loads(Path(args.rollback).read_text(encoding="utf-8"))
                _print_json(organize.rollback(entries, dry_run=not args.apply))
            else:
                pipeline.run_watch(db, watch_dirs=args.watch_dirs, once=True, apply=args.apply,
                                   mode=args.mode, library_root=args.library_root,
                                   assets=not args.no_assets, probe=args.probe)
        elif args.cmd == "build":
            _print_json(pipeline.run_build(sanitize=args.sanitize))
        elif args.cmd == "run":
            _print_json(pipeline.run_all(db, roots=args.roots, limit=args.limit,
                                         assets=not args.no_assets, sanitize=args.sanitize))
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

