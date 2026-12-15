"""High-level pipeline operations used by the CLI."""
import json
import sys
import time
from pathlib import Path

from . import enrich, organize, scanner, watcher
from .common import C, now_iso
from .db import connect, finish_run, init, log, start_run


def _write_report(data_dir: Path, name: str, payload: dict, lines):
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / f"{name}_{time.strftime('%Y%m%d_%H%M%S')}.md"
    text = "\n".join(lines) + "\n\n```json\n" + json.dumps(payload, ensure_ascii=False, indent=2) + "\n```\n"
    path.write_text(text, encoding="utf-8")
    return path


def run_scan(db, roots=None, dry_run=False, prune=False):
    results = scanner.scan_all(db, roots=roots, dry_run=dry_run, prune=prune)
    lines = ["# scan report", f"time: {now_iso()}", f"dry_run: {dry_run}"]
    for r in results:
        lines.append(f"- {r.get('root')} [{r.get('section')}] seen={r.get('seen')} "
                     f"new={r.get('new')} existing={r.get('existing')} removed={r.get('removed')}")
    path = _write_report(C.DATA_DIR, "scan", {"results": results}, lines)
    print("\n".join(lines))
    print("report:", path)
    return results


def _rows_to_enrich(db, limit=0, retry='pending,unmatched'):
    statuses = [s.strip() for s in retry.split(",") if s.strip()]
    placeholders = ",".join("?" for _ in statuses)
    sql = (f"SELECT * FROM items WHERE section IN ('movie','tv') AND "
           f"(meta_status IS NULL OR meta_status IN ({placeholders}) OR parsed_title IS NULL OR parsed_title='') "
           f"ORDER BY id")
    rows = db.execute(sql, statuses).fetchall()
    if limit:
        rows = rows[:limit]
    return rows


def run_enrich(db, limit=0, assets=True, use_llm=False, opensub=False, probe=False, dry_run=False):
    run_id = start_run(db, "enrich")
    opts = enrich.opts_with(assets=assets, llm=use_llm, opensub=opensub, probe=probe, dry_run=dry_run)
    rows = _rows_to_enrich(db, limit=limit)
    print("to enrich:", len(rows), flush=True)
    counts = {"ok": 0, "unmatched": 0, "skipped": 0, "review": 0}
    samples = []
    sources = {}
    for i, row in enumerate(rows, 1):
        res = enrich.enrich_row(db, row, opts=opts)
        st = res.get("status", "skipped")
        counts[st] = counts.get(st, 0) + 1
        if st == "ok":
            sources[res.get("source", "")] = sources.get(res.get("source", ""), 0) + 1
        if res.get("review"):
            counts["review"] += 1
        if len(samples) < 12 and st != "ok":
            samples.append(res)
        if i % 25 == 0:
            db.commit()
            print(f"  {i}/{len(rows)} {counts}", flush=True)
    db.commit()
    summary = {"total": len(rows), "counts": counts, "sources": sources, "dry_run": dry_run}
    finish_run(db, run_id, json.dumps(summary, ensure_ascii=False))
    lines = ["# enrich report", f"time: {now_iso()}", f"total: {len(rows)}", f"counts: {counts}",
             f"sources: {sources}"] + [f"- {s}" for s in samples]
    path = _write_report(C.DATA_DIR, "enrich", summary, lines)
    print("\n".join(lines))
    print("report:", path)
    return summary


def run_watch(db, watch_dirs=None, once=False, apply=False, mode="move", interval=60,
              cycles=0, library_root=None, assets=True, probe=False):
    watch_dirs = watch_dirs or C.INCOMING_DIRS
    library_root = Path(library_root) if library_root else Path(C.LIBRARY_ROOT)
    cycles_done = 0
    all_reports = []
    while True:
        ready = watcher.poll_once(db, watch_dirs, once=once)
        opts = enrich.opts_with(assets=assets, probe=probe, dry_run=False)
        transfers, skipped, review = organize.import_files(
            db, ready, library_root, apply=apply, mode=mode, opts=opts,
            watch_root=Path(watch_dirs[0]) if watch_dirs else None)
        report = {"ready": len(ready), "transfers": transfers, "skipped": skipped, "review": review,
                  "apply": apply, "mode": mode, "library_root": str(library_root)}
        all_reports.append(report)
        if ready:
            print(f"watch: ready={len(ready)} transferred={sum(1 for t in transfers if t.get('ok'))} "
                  f"skipped={len(skipped)} apply={apply}", flush=True)
            if apply:
                rb = [t for t in transfers if t.get("ok")]
                if rb:
                    print("rollback file:", organize.write_rollback(C.DATA_DIR, rb))
                log(db, "info", "watch", f"imported {len(rb)} files")
        cycles_done += 1
        if once or (cycles and cycles_done >= cycles):
            break
        time.sleep(max(5, interval))
    summary = {"cycles": cycles_done, "reports": all_reports}
    lines = ["# watch report", f"time: {now_iso()}", f"watch_dirs: {[str(d) for d in watch_dirs]}",
             f"cycles: {cycles_done}", f"apply: {apply}"]
    for r in all_reports:
        lines.append(f"- ready={r['ready']} planned={len(r['transfers'])} skipped={len(r['skipped'])}")
        for t in r["transfers"]:
            lines.append(f"  - {Path(t['src']).name} -> {t.get('rel_path')} ok={t.get('ok')}")
    path = _write_report(C.DATA_DIR, "watch", summary, lines)
    print("\n".join(lines))
    print("report:", path)
    return summary


def run_build(sanitize=None):
    import build_site
    argv = []
    if sanitize is None:
        sanitize = False
    if sanitize:
        argv.append("--sanitize")
    build_site.main(argv)
    return {"sanitize": bool(sanitize), "site_dir": str(C.SITE_DIR)}


def run_all(db, roots=None, limit=0, assets=True, sanitize=False, once=True):
    start = time.time()
    scan = run_scan(db, roots=roots, dry_run=False)
    enrich_summary = run_enrich(db, limit=limit, assets=assets)
    build = run_build(sanitize=sanitize)
    return {"seconds": round(time.time() - start, 1), "scan": scan, "enrich": enrich_summary, "build": build}
