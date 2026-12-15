"""Enrich catalogue rows with metadata, posters, subtitles, trailers and probes."""
import json
from pathlib import Path

from . import classify, dedupe, llm, localcache, metadata, probe as probe_mod, subtitles
from .common import C, now_iso

DEFAULT_OPTS = {"dry_run": False, "assets": True, "llm": False, "opensub": False, "probe": False}


def opts_with(**kw):
    o = dict(DEFAULT_OPTS)
    o.update(kw)
    return o


def _get(row, key, default=None):
    try:
        return row[key]
    except (IndexError, KeyError):
        return default


def item_path(row):
    rel = row["rel_path"]
    for base in (C.NAS_ROOT, C.LIBRARY_ROOT):
        if base and str(base) not in ("", "."):
            p = Path(base) / rel
            if p.exists():
                return p
    return None


def parse_row(db, row, dry_run=False):
    rel = row["rel_path"]
    fn = row["filename"] or Path(rel).name
    parts = rel.split("/")
    dirs = parts[1:-1] if len(parts) > 2 else []
    info = classify.classify_file(fn, dirs)
    if not dry_run:
        db.execute(
            "UPDATE items SET parsed_title=?, parsed_year=?, updated_at=? WHERE id=?",
            (info.get("title") or "", info.get("year"), now_iso(), row["id"]),
        )
    return info


def _apply(db, item_id, fields):
    if not fields:
        return
    cols = list(fields.keys())
    db.execute(
        "UPDATE items SET " + ", ".join(f"{c}=?" for c in cols) + ", updated_at=? WHERE id=?",
        (*[fields[c] for c in cols], now_iso(), item_id),
    )


def _json(v):
    return json.dumps(v, ensure_ascii=False)


def _from_tmdb(title, year, assets):
    """Try TMDB search + details. Returns (fields, score) or (None, score)."""
    results = metadata.search_movie(title, year)
    best, score = metadata.pick_best(results, title, year)
    if not best and year:
        results = metadata.search_movie(title, None)
        best, score = metadata.pick_best(results, title, None)
    if not best:
        return None, score
    det = metadata.fetch_details(best["id"], "movie")
    if det:
        d = metadata.extract_details(det, "movie")
    else:
        rel = (best.get("release_date") or "")[:4]
        d = {
            "tmdb_id": best.get("id"), "title": best.get("title") or "",
            "original_title": best.get("original_title") or "",
            "year": int(rel) if rel.isdigit() else None,
            "release_date": best.get("release_date") or "",
            "rating": round(float(best.get("vote_average") or 0), 1) or None,
            "votes": int(best.get("vote_count") or 0), "runtime": None, "genres": [],
            "language": best.get("original_language") or "", "country": [],
            "overview": best.get("overview") or "", "director": "", "cast_json": [],
            "poster_path": best.get("poster_path") or "",
            "backdrop_path": best.get("backdrop_path") or "", "trailer_url": "",
        }
    tid = d.get("tmdb_id")
    poster = backdrop = ""
    if assets and tid:
        if d.get("poster_path"):
            fn = f"tmdb_{tid}.jpg"
            if metadata.download_image(C.TMDB_IMG + "/w342" + d["poster_path"], C.POSTER_DIR / fn):
                poster = "assets/posters/" + fn
        if d.get("backdrop_path"):
            fn = f"tmdb_{tid}.jpg"
            if metadata.download_image(C.TMDB_IMG + "/w780" + d["backdrop_path"], C.BACKDROP_DIR / fn):
                backdrop = "assets/backdrops/" + fn
    fields = {
        "tmdb_id": tid, "title": d.get("title") or title,
        "original_title": d.get("original_title") or "", "year": d.get("year") or year,
        "release_date": d.get("release_date") or "", "rating": d.get("rating"),
        "votes": d.get("votes") or 0, "runtime": d.get("runtime"),
        "genres": _json(d.get("genres") or []), "language": d.get("language") or "",
        "country": _json(d.get("country") or []), "overview": d.get("overview") or "",
        "director": d.get("director") or "", "cast_json": _json(d.get("cast_json") or []),
        "poster": poster, "backdrop": backdrop, "trailer_url": d.get("trailer_url") or "",
        "meta_status": "ok", "match_score": score, "matched_by": "tmdb",
        "match_source": "tmdb", "searched_at": now_iso(),
    }
    return fields, score

def _from_cache(cache, title, year, source):
    return {
        "tmdb_id": cache.get("tmdb_id"), "title": cache.get("title") or title,
        "original_title": cache.get("original_title") or "",
        "year": cache.get("year") or year, "release_date": cache.get("release_date") or "",
        "rating": cache.get("rating"), "votes": cache.get("votes") or 0,
        "runtime": cache.get("runtime") or None, "genres": _json(cache.get("genres") or []),
        "language": cache.get("language") or "",
        "country": _json(cache.get("country") or []), "overview": cache.get("overview") or "",
        "director": cache.get("director") or "", "cast_json": _json(cache.get("cast_json") or []),
        "poster": cache.get("poster") or "", "backdrop": cache.get("backdrop") or "",
        "trailer_url": cache.get("trailer_url") or "",
        "meta_status": "ok", "matched_by": source, "match_source": source,
        "searched_at": now_iso(),
    }


def _extras(db, row, full_path, opts, result):
    """Fingerprint, subtitles, probe (kept outside the matching step)."""
    fields = {}
    if not full_path or not Path(full_path).exists():
        return fields
    fp = _get(row, "fingerprint") or ""
    if not fp:
        fp = dedupe.fingerprint(full_path)
        if fp:
            fields["fingerprint"] = fp
    subs = subtitles.find_sidecars(full_path, base_hint=C.NAS_ROOT)
    if opts.get("opensub") and not subs:
        subs = subtitles.fetch_opensubtitles(
            full_path, _get(row, "title") or _get(row, "parsed_title") or "",
            _get(row, "parsed_year"))
    if subs:
        fields["sub_paths"] = _json(subs)
        result["subs"] = len(subs)
    if opts.get("probe") and not _get(row, "probed_at"):
        p = probe_mod.probe_and_store(db, row["id"], full_path, dry_run=opts.get("dry_run"))
        if p:
            result["play_flags"] = p.get("play_flags")
            if p.get("probe_subs") and not subs:
                result["embedded_subs"] = p["probe_subs"]
    return fields


def enrich_row(db, row, opts=None):
    """Fill metadata for one items row. Never raises; returns a small result dict."""
    opts = opts or dict(DEFAULT_OPTS)
    dry = opts.get("dry_run")
    result = {"id": row["id"], "status": "skipped", "source": ""}
    title = _get(row, "parsed_title") or ""
    year = _get(row, "parsed_year")
    if not title:
        info = parse_row(db, row, dry_run=dry)
        title = info.get("title") or ""
        year = year or info.get("year")
    full_path = item_path(row)
    fields = {}
    if _get(row, "meta_status") == "ok" and _get(row, "title"):
        result["status"] = "ok"
        result["source"] = _get(row, "match_source") or _get(row, "matched_by") or "existing"
        result["title"] = _get(row, "title")
        fields.update(_extras(db, row, full_path, opts, result))
        if fields and not dry:
            _apply(db, row["id"], fields)
        return result

    # 1) TMDB online
    tok, key = C.load_tmdb_creds()
    if title and (tok or key):
        f, score = _from_tmdb(title, year, opts.get("assets", True))
        if f:
            fields.update(f)
    # 2) local data.js cache
    if not fields and title:
        cache, score = localcache.lookup_datajs(title, year)
        if cache and score >= 0.6:
            fields.update(_from_cache(cache, title, year, "datajs-cache"))
            fields["match_score"] = score
    # 3) legacy sqlite
    if not fields and title:
        legacy, score = localcache.lookup_legacy(title, year)
        if legacy and score >= 0.6:
            fields.update(_from_cache(legacy, title, year, "legacy-db"))
            fields["match_score"] = score
    if fields:
        result["status"] = "ok"
        result["source"] = fields.get("match_source", "")
        result["title"] = fields.get("title")
    else:
        # not matched: optional LLM disambiguation -> human review queue
        result["status"] = "unmatched"
        review_payload = None
        if opts.get("llm") and title and llm.available():
            cand = llm.disambiguate(title, year, hint=Path(row["rel_path"]).name)
            if cand:
                review_payload = {"candidate": cand, "parsed_title": title, "year": year}
                result["llm"] = cand
        fields["meta_status"] = "unmatched"
        fields["searched_at"] = now_iso()
        if not dry and review_payload:
            from .db import upsert_task  # local import avoids a cycle at module load
            upsert_task(db, "review", "needs_review", item_id=row["id"],
                        src_path=row["rel_path"], payload=review_payload)
            result["review"] = True
    fields.update(_extras(db, row, full_path, opts, result))
    if not dry:
        _apply(db, row["id"], fields)
    return result


def list_reviews(db, status="needs_review"):
    return [dict(r) for r in db.execute(
        "SELECT * FROM agent_tasks WHERE kind='review' AND status=? ORDER BY id", (status,))]


def accept_review(db, task_id):
    """Apply the LLM candidate as parsed title/year and re-queue for enrichment."""
    row = db.execute("SELECT * FROM agent_tasks WHERE id=? AND kind='review'", (task_id,)).fetchone()
    if not row:
        return None
    payload = json.loads(row["payload"] or "{}")
    cand = payload.get("candidate") or {}
    title, year = cand.get("title") or "", cand.get("year")
    if row["item_id"] and title:
        db.execute(
            "UPDATE items SET parsed_title=?, parsed_year=?, meta_status='pending', updated_at=? WHERE id=?",
            (title, year, now_iso(), row["item_id"]),
        )
    db.execute("UPDATE agent_tasks SET status='done', updated_at=? WHERE id=?", (now_iso(), task_id))
    db.commit()
    return {"task_id": task_id, "item_id": row["item_id"], "title": title, "year": year}


def reject_review(db, task_id):
    db.execute("UPDATE agent_tasks SET status='rejected', updated_at=? WHERE id=?", (now_iso(), task_id))
    db.commit()
    return {"task_id": task_id, "status": "rejected"}

