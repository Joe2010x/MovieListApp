"""Offline metadata fallbacks: existing data.js and an optional legacy SQLite DB."""
import json
import os
import re
import sqlite3
from pathlib import Path

from .common import C

_INDEX_CACHE = {"path": None, "data": None}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (s or "").lower())


def _find_datajs():
    candidates = [
        Path(os.environ.get("MOVIE_DATAJS", "")) if os.environ.get("MOVIE_DATAJS") else None,
        C.SITE_DIR / "data.js",
        C.ROOT / "data.js",
    ]
    for p in candidates:
        if p and p.is_file():
            return p
    return None


def load_datajs_index():
    """Parse window.LIBRARY = {...}; from a built data.js into lookup maps."""
    path = _find_datajs()
    if not path:
        return None
    if _INDEX_CACHE["path"] == str(path) and _INDEX_CACHE["data"] is not None:
        return _INDEX_CACHE["data"]
    try:
        raw = path.read_text(encoding="utf-8", errors="replace").strip()
        raw = re.sub(r"^window\.LIBRARY\s*=\s*", "", raw)
        raw = raw.rstrip(";").strip()
        lib = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None
    by_title, by_orig, by_title_year = {}, {}, {}
    for m in lib.get("movies") or []:
        if m.get("raw"):
            continue
        nt = _norm(m.get("title") or "")
        no = _norm(m.get("orig") or "")
        yr = m.get("year")
        if nt:
            by_title.setdefault(nt, m)
            by_title_year.setdefault((nt, yr), m)
        if no:
            by_orig.setdefault(no, m)
    data = {"by_title": by_title, "by_orig": by_orig, "by_title_year": by_title_year,
            "movies": lib.get("movies") or [], "path": str(path)}
    _INDEX_CACHE["path"] = str(path)
    _INDEX_CACHE["data"] = data
    return data


def lookup_datajs(title, year=None):
    """Return a catalogue-like dict built from data.js, or (None, score)."""
    idx = load_datajs_index()
    if not idx or not title:
        return None, 0.0
    nt = _norm(title)
    m = idx["by_title_year"].get((nt, year)) or idx["by_orig"].get(nt) or idx["by_title"].get(nt)
    score = 0.0
    if not m:
        # substring matching for slightly different names
        for k, cand in idx["by_title"].items():
            if len(k) >= 3 and len(nt) >= 3 and (k in nt or nt in k):
                m, score = cand, 0.6
                break
        if not m:
            return None, 0.0
    else:
        score = 0.85 if (m.get("year") == year or not year) else 0.6
    files = m.get("files") or []
    out = {
        "title": m.get("title") or "", "original_title": m.get("orig") or "",
        "year": m.get("year"), "release_date": "", "rating": m.get("rating"),
        "votes": m.get("votes") or 0, "runtime": m.get("runtime") or 0,
        "genres": m.get("genres") or [], "language": m.get("lang") or "",
        "country": m.get("country") or [], "overview": m.get("overview") or "",
        "director": m.get("director") or "", "cast_json": m.get("cast") or [],
        "tmdb_id": m.get("tmdb"), "poster": m.get("poster") or "",
        "backdrop": m.get("backdrop") or "", "trailer_url": m.get("trailer") or "",
        "source_file": files[0].get("p") if files else "",
    }
    return out, score


def load_legacy_rows():
    """Rows from an optional MOVIE_LEGACY_DB SQLite file, keyed by normalised title."""
    path = os.environ.get("MOVIE_LEGACY_DB", "").strip()
    if not path or not Path(path).exists():
        return {}
    try:
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT * FROM items WHERE meta_status='ok' AND title IS NOT NULL AND title<>''"
        ).fetchall()
        db.close()
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for r in rows:
        d = dict(r)
        for key in ("title", "original_title"):
            n = _norm(d.get(key) or "")
            if n:
                out.setdefault(n, d)
    return out


def lookup_legacy(title, year=None):
    if not title:
        return None, 0.0
    rows = load_legacy_rows()
    nt = _norm(title)
    d = rows.get(nt)
    if not d:
        return None, 0.0
    score = 0.8 if (not year or d.get("year") == year) else 0.55
    return d, score
