"""Build site/data.js from SQLite and copy poster assets into site/.

Usage:
    python build_site.py               # normal build (posters + backdrops copied)
    python build_site.py --sanitize    # no third-party images, demo-safe output
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

RES_PATTERNS = [
    (re.compile(r"(?i)2160p|4k|uhd"), "4K"),
    (re.compile(r"(?i)1080[pi]"), "1080p"),
    (re.compile(r"(?i)720p"), "720p"),
    (re.compile(r"(?i)576p|480p"), "480p"),
]
PLAY_RANK = {"all": 2, "desk": 1, "none": 0, "": 0}

PLACEHOLDER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="342" height="513" viewBox="0 0 342 513">'
    '<rect width="342" height="513" fill="#151923"/>'
    '<text x="171" y="256" fill="#5d6580" font-family="sans-serif" font-size="22" text-anchor="middle">No Image</text>'
    '</svg>\n'
)


def detect_res(*names: str) -> str:
    joined = " ".join(str(n) for n in names if n)
    for rx, label in RES_PATTERNS:
        if rx.search(joined):
            return label
    return ""


def lang_bucket(code: str) -> str:
    code = (code or "").lower()
    if code in ("zh", "cn", "yue", "bo"):
        return "zh"
    if code == "en":
        return "en"
    if code == "ja":
        return "ja"
    if code == "ko":
        return "ko"
    return "other"


def jloads(s, default):
    if not s:
        return default
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        return default


def file_dict(r, res, sanitize):
    pl = r.get("play_flags") or ""
    pn = r.get("play_note") or ""
    if pl == "desk" and r.get("probe_vcodec") == "av1":
        pn = (pn + "（AV1 编码：iPhone/iPad 仅 A17 Pro / M3 之后的新机型支持）").strip()
    path = r["rel_path"]
    if sanitize:
        path = "media/" + os.path.basename(path)
    return {"p": path, "s": r.get("size") or 0, "q": res, "pl": pl, "pn": pn}


def finalize_play(items):
    for it in items:
        files = it.get("files") or []
        best = max(files, key=lambda f: PLAY_RANK.get(f.get("pl") or "", 0)) if files else {}
        it["play"] = best.get("pl") or "none"
        it["pnote"] = best.get("pn") or ""
    return items


def rows_as_dicts(db, sql):
    cur = db.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _asset_ok(rel):
    return bool(rel) and (C.DATA_DIR / rel.replace("assets/", "", 1)).exists()


def build_movies(db, sanitize=False):
    rows = rows_as_dicts(
        db, "SELECT * FROM items WHERE section='movie' AND meta_status NOT IN ('episode','skip') ORDER BY id"
    )
    ok, raws, order = {}, {}, []
    for r in rows:
        res = detect_res(r.get("filename"), r.get("folder_path"))
        f = file_dict(r, res, sanitize)
        if r.get("meta_status") == "ok" and r.get("tmdb_id"):
            key = "t" + str(r["tmdb_id"])
            if key not in ok:
                poster = "" if sanitize else (r.get("poster") or "")
                backdrop = "" if sanitize else (r.get("backdrop") or "")
                if poster and not _asset_ok(poster):
                    poster = ""
                if backdrop and not _asset_ok(backdrop):
                    backdrop = ""
                ok[key] = {
                    "id": key, "tmdb": r["tmdb_id"],
                    "title": r.get("title") or r.get("parsed_title") or "",
                    "orig": r.get("original_title") or "", "year": r.get("year"),
                    "rating": r.get("rating"), "votes": r.get("votes") or 0,
                    "runtime": r.get("runtime") or 0, "genres": jloads(r.get("genres"), []),
                    "lang": lang_bucket(r.get("language")), "country": jloads(r.get("country"), []),
                    "overview": r.get("overview") or "", "director": r.get("director") or "",
                    "cast": jloads(r.get("cast_json"), []), "poster": poster, "backdrop": backdrop,
                    "trailer": r.get("trailer_url") or "",
                    "subs": [os.path.basename(p) for p in jloads(r.get("sub_paths"), [])],
                    "res": res, "files": [f],
                }
                order.append(key)
            else:
                ok[key]["files"].append(f)
                if not ok[key]["res"] or (res == "4K" and ok[key]["res"] != "4K"):
                    ok[key]["res"] = res or ok[key]["res"]
        else:
            title = r.get("parsed_title") or os.path.splitext(r.get("filename") or "")[0]
            year = r.get("parsed_year")
            gkey = "raw:" + re.sub(r"\s+", "", (title or "").lower()) + ":" + str(year or "")
            if gkey not in raws:
                raws[gkey] = {
                    "id": "r" + str(r["id"]), "raw": True, "title": title, "orig": "", "year": year,
                    "rating": None, "votes": 0, "runtime": 0, "genres": [],
                    "lang": "other", "country": [], "overview": "", "director": "", "cast": [],
                    "poster": "", "backdrop": "", "trailer": "",
                    "subs": [os.path.basename(p) for p in jloads(r.get("sub_paths"), [])],
                    "res": res, "files": [f],
                }
                order.append(gkey)
            else:
                raws[gkey]["files"].append(f)
    out = []
    for k in order:
        if k in ok:
            out.append(ok[k])
        else:
            item = raws[k]
            item["id"] = "r" + item["id"][1:]
            out.append(item)
    return finalize_play(out)

def copy_assets(sanitize=False):
    total = 0
    if sanitize:
        dst = C.SITE_DIR / "assets" / "placeholder.svg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(PLACEHOLDER_SVG, encoding="utf-8")
        print("copied assets: 0 (sanitize, placeholder.svg written)")
        return 0
    pairs = [("posters", "assets/posters"), ("backdrops", "assets/backdrops")]
    for src_name, dst_rel in pairs:
        src = C.DATA_DIR / src_name
        dst = C.SITE_DIR / dst_rel
        dst.mkdir(parents=True, exist_ok=True)
        if not src.exists():
            continue
        for fn in src.iterdir():
            if not fn.is_file() or fn.name.endswith(".part"):
                continue
            target = dst / fn.name
            if (not target.exists()) or target.stat().st_size != fn.stat().st_size:
                shutil.copy2(fn, target)
                total += 1
    print("copied assets:", total)
    return total


def build(db, sanitize=False):
    movies = build_movies(db, sanitize=sanitize)
    now = time.strftime("%Y-%m-%d %H:%M")
    lib = {
        "generated": now,
        "total": len(movies),
        "config": {
            "nasHost": "" if sanitize else C.NAS_HOST,
            "nasShare": os.environ.get("MOVIE_NAS_SHARE", "Movie"),
        },
        "movies": movies,
    }
    C.SITE_DIR.mkdir(parents=True, exist_ok=True)
    (C.SITE_DIR / "data.js").write_text(
        "window.LIBRARY = " + json.dumps(lib, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    copy_assets(sanitize=sanitize)
    n_ok = sum(1 for m in movies if not m.get("raw"))
    n_raw = len(movies) - n_ok
    with_poster = sum(1 for m in movies if m.get("poster"))
    print(f"movies: {len(movies)} (matched {n_ok}, raw {n_raw}, poster {with_poster}); "
          f"files {sum(len(m['files']) for m in movies)}")
    print("data.js:", round((C.SITE_DIR / "data.js").stat().st_size / 1024), "KB")
    return movies


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sanitize", action="store_true", help="strip images/paths for a public build")
    args = ap.parse_args(argv)
    sanitize = args.sanitize or os.environ.get("MOVIE_SANITIZE") == "1"
    db = sqlite3.connect(C.DB_PATH)
    build(db, sanitize=sanitize)
    db.close()


if __name__ == "__main__":
    main()

