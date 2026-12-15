"""Match 电影 rows to TMDB, fetch zh-CN details, cache JSON and download posters/backdrops."""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

AUTH = {"Authorization": "Bearer " + C.TMDB_READ_TOKEN}
API = "https://api.themoviedb.org/3"
EPISODE_RE = re.compile(r"(?i)(?<![A-Za-z0-9])S\d{1,2}\s*E\d{1,2}(?![A-Za-z0-9])|第\s*\d{1,3}\s*[集话]|全\s*\d{1,3}\s*集|EP?\s*\d{1,3}(?![0-9])|Season\s*\d{1,2}")
lock = threading.Lock()
_client = None


def client():
    global _client
    if _client is None:
        _client = httpx.Client(headers=AUTH, timeout=25.0, limits=httpx.Limits(max_connections=16))
    return _client


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[\s\-_:：,.，。!！?？'\"·•~()（）\[\]【】]+", "", s)
    return s


def sim(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if len(a) >= 2 and (a in b or b in a):
        # substring overlap, scale by length ratio (so a longer, closer title beats a short franchise name)
        short, long_ = sorted((a, b), key=len)
        return 0.6 + 0.4 * len(short) / len(long_)
    return SequenceMatcher(None, a, b).ratio()


def cache_get(key):
    p = C.TMDB_CACHE_DIR / (hashlib.md5(key.encode()).hexdigest() + ".json")
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None
    return None


def cache_put(key, val):
    C.TMDB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p = C.TMDB_CACHE_DIR / (hashlib.md5(key.encode()).hexdigest() + ".json")
    p.write_text(json.dumps(val, ensure_ascii=False), encoding="utf-8")


def tmdb_get(path, params):
    key = path + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
    c = cache_get(key)
    if c is not None:
        return c
    for attempt in range(4):
        try:
            r = client().get(API + path, params=params)
            if r.status_code == 429:
                time.sleep(2 + attempt * 2)
                continue
            r.raise_for_status()
            j = r.json()
            cache_put(key, j)
            return j
        except Exception:  # noqa: BLE001
            time.sleep(1 + attempt * 1.5)
    return None


def search_movie(query, year=None, lang="en-US"):
    params = {"query": query, "language": lang, "include_adult": "false", "page": 1}
    if year:
        params["year"] = str(year)
    j = tmdb_get("/search/movie", params)
    return (j or {}).get("results", []) or []


CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
STOP_QUERIES = {norm(s) for s in ("特效", "高清", "中字", "双字", "中英", "中英双字", "国语", "粤语", "英语", "电影", "剧集",
                                  "修正", "修正版", "风格", "高码", "高码版", "无水印", "蓝光", "未删减", "完整版",
                                  "外挂", "内嵌", "预告片", "花絮", "中文字幕", "双语字幕", "高清版")}


def is_stop_query(q: str) -> bool:
    return norm(q) in STOP_QUERIES


def score_candidate(cand, queries, year, zh_cand=None):
    best = 0.0
    c_title, c_orig = cand.get("title", ""), cand.get("original_title", "")
    z_t = (zh_cand or {}).get("title", "")
    z_o = (zh_cand or {}).get("original_title", "")
    for q in queries:
        s = max(sim(q, c_title), sim(q, c_orig), sim(q, z_t) if z_t else 0.0, sim(q, z_o) if z_o else 0.0)
        if s > best:
            best = s
    s0 = best
    cy = None
    rd = cand.get("release_date") or ""
    if len(rd) >= 4 and rd[:4].isdigit():
        cy = int(rd[:4])
    if year and cy:
        d = abs(year - cy)
        if d == 0:
            best += 0.15
        elif d == 1:
            best += 0.05
        elif d >= 3:
            best -= 0.35
        elif d == 2:
            best -= 0.15
    votes = cand.get("vote_count") or 0
    best += min(0.05, (votes / 5000) ** 0.5 * 0.05)
    return best, s0


def _collect(queries, year):
    seen = {}
    zh = {}
    for q in queries:
        if not q or len(norm(q)) < 1:
            continue
        if year:
            for c in search_movie(q, year):
                seen.setdefault(c["id"], c)
        if not seen or (year and len(seen) < 3):
            for c in search_movie(q):  # no year restriction
                seen.setdefault(c["id"], c)
        # Chinese query: also ask TMDB in zh-CN so translated titles can be compared
        if CJK_RE.search(q):
            zres = search_movie(q, year, "zh-CN") if year else []
            if not zres:
                zres = search_movie(q, None, "zh-CN")
            for c in zres:
                seen.setdefault(c["id"], c)
                zh.setdefault(c["id"], c)
    return seen, zh


def _rank(seen, zh, queries, year):
    ranked = sorted(((score_candidate(c, queries, year, zh.get(c["id"])), c) for c in seen.values()),
                    key=lambda x: -x[0][0])
    return ranked[0]


def _acceptable(c, s, s0, year):
    if not c or s < 0.62 or s0 < 0.72:
        return False
    rd = c.get("release_date") or ""
    if year and len(rd) >= 4 and rd[:4].isdigit() and abs(year - int(rd[:4])) >= 3:
        return False
    return True


def pick_best(queries, year):
    if not queries:
        return None, 0.0, 0.0, ""
    seen, zh = _collect(queries, year)
    if not seen:
        return None, 0.0, 0.0, ""
    # stage 1: judge by the primary title alone (so a short franchise prefix cannot hijack a full title)
    (s, s0), c = _rank(seen, zh, [queries[0]], year)
    if _acceptable(c, s, s0, year):
        return c, s, s0, queries[0]
    # stage 2: fall back to all alternate candidates
    (s, s0), c = _rank(seen, zh, queries, year)
    return c, s, s0, queries[0]


def fetch_details(tmdb_id):
    j = tmdb_get(f"/movie/{tmdb_id}", {"language": "zh-CN", "append_to_response": "credits"})
    if j is None:
        return None
    if not (j.get("overview") or "").strip():
        en = tmdb_get(f"/movie/{tmdb_id}", {"language": "en-US", "append_to_response": "credits"})
        if en and (en.get("overview") or "").strip():
            j["overview"] = en["overview"]
    return j


def download(url, dest: Path):
    if dest.exists() and dest.stat().st_size > 1000:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(3):
        try:
            with client().stream("GET", url) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_bytes(65536):
                        f.write(chunk)
            os.replace(tmp, dest)
            return True
        except Exception:  # noqa: BLE001
            time.sleep(1 + attempt)
    return False


def process_row(row):
    rid, filename, folder, parsed_title, parsed_year, rel_path = row
    # TV episodes living inside 电影 are not movies
    if EPISODE_RE.search(filename) or EPISODE_RE.search(folder.split("/")[-1] if folder else ""):
        return rid, {"meta_status": "episode"}
    stem = os.path.splitext(filename)[0]
    lp = stem.lower()
    if "sample" in lp or "预告" in stem or "花絮" in stem or "trailer" in lp or "extras" in lp \
            or "featurette" in lp or "幕后" in stem or "特辑" in stem or "访谈" in stem or "interview" in lp:
        return rid, {"meta_status": "skip"}
    if re.fullmatch(r"\d{1,3}", stem.strip()):
        return rid, {"meta_status": "episode"}
    from parse_movie import parse_movie_name
    parts = (folder or "").split("/")
    p = parse_movie_name(filename, parts[-1] if parts else "", parts[-2] if len(parts) > 1 else "")
    queries = []
    for q in p["candidates"] + ([parsed_title] if parsed_title else []):
        q = (q or "").strip()
        if q and q not in queries:
            queries.append(q)
    queries = [q for q in queries if len(norm(q)) >= 2 and not is_stop_query(q)][:6]
    year = parsed_year or p["year"]
    if not queries:
        return rid, {"meta_status": "unmatched", "match_score": 0.0, "matched_by": "no-query"}
    cand, score, s0, by = pick_best(queries, year)
    cy = None
    if cand:
        rd0 = cand.get("release_date") or ""
        if len(rd0) >= 4 and rd0[:4].isdigit():
            cy = int(rd0[:4])
    bad_year = bool(year and cy and abs(year - cy) >= 3)
    if not cand or score < 0.62 or s0 < 0.72 or bad_year:
        return rid, {"meta_status": "unmatched", "match_score": round(score, 3), "matched_by": by,
                     "parsed_title": p["title"], "parsed_year": year}
    det = fetch_details(cand["id"])
    if det is None:
        return rid, {"meta_status": "error", "match_score": round(score, 3), "matched_by": by}
    poster_rel = backdrop_rel = ""
    if det.get("poster_path"):
        fn = f"posters/tmdb_{det['id']}.jpg"
        if download(C.TMDB_IMG + "/w342" + det["poster_path"], C.DATA_DIR / fn):
            poster_rel = "assets/" + fn
    if det.get("backdrop_path"):
        fn = f"backdrops/tmdb_{det['id']}.jpg"
        if download(C.TMDB_IMG + "/w780" + det["backdrop_path"], C.DATA_DIR / fn):
            backdrop_rel = "assets/" + fn
    genres = [g["name"] for g in det.get("genres") or []]
    countries = [c["name"] for c in det.get("production_countries") or []]
    credits = det.get("credits") or {}
    cast = [{"name": c.get("name"), "role": c.get("character") or ""} for c in (credits.get("cast") or [])[:8]]
    director = next((c.get("name") for c in (credits.get("crew") or []) if c.get("job") == "Director"), "")
    rd = det.get("release_date") or ""
    out = {
        "meta_status": "ok",
        "match_score": round(score, 3),
        "matched_by": by,
        "tmdb_id": det["id"],
        "title": det.get("title") or "",
        "original_title": det.get("original_title") or "",
        "year": int(rd[:4]) if len(rd) >= 4 and rd[:4].isdigit() else year,
        "release_date": rd,
        "rating": round(float(det.get("vote_average") or 0), 1),
        "votes": det.get("vote_count") or 0,
        "runtime": det.get("runtime") or 0,
        "genres": json.dumps(genres, ensure_ascii=False),
        "language": det.get("original_language") or "",
        "country": json.dumps(countries, ensure_ascii=False),
        "overview": (det.get("overview") or "").strip(),
        "director": director or "",
        "cast_json": json.dumps(cast, ensure_ascii=False),
        "poster": poster_rel,
        "backdrop": backdrop_rel,
        "parsed_title": p["title"],
        "parsed_year": year,
        "searched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    return rid, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--retry-unmatched", action="store_true")
    ap.add_argument("--recheck-low", type=float, default=0.0, help="re-evaluate ok rows below this score")
    args = ap.parse_args()
    db = sqlite3.connect(C.DB_PATH, check_same_thread=False)
    if args.reset:
        db.execute("UPDATE items SET meta_status='pending' WHERE section='movie' AND meta_status<>'manual'")
        db.commit()
    if args.recheck_low:
        db.execute("UPDATE items SET meta_status='pending' WHERE section='movie' AND meta_status='ok' AND match_score < ?",
                   (args.recheck_low,))
        db.commit()
    if args.retry_unmatched:
        db.execute("UPDATE items SET meta_status='pending' WHERE section='movie' AND meta_status='unmatched'")
        db.commit()
    # pre-pass: numeric-prefixed episode files inside a folder = a TV season living in 电影/ -> episode
    from collections import defaultdict
    numre = re.compile(r"^\s*\d{1,3}(?![0-9])")
    byfolder = defaultdict(list)
    for i, fn, folder, st in db.execute("SELECT id, filename, folder_path, meta_status FROM items WHERE section='movie'"):
        if st == "pending" and numre.match(fn):
            byfolder[folder].append(i)
    n_ep = 0
    for folder, ids in byfolder.items():
        if len(ids) >= 3:
            db.executemany("UPDATE items SET meta_status='episode' WHERE id=?", [(i,) for i in ids])
            n_ep += len(ids)
    if n_ep:
        db.commit()
        print("numeric episode folders -> episode:", n_ep)
    q = ("SELECT id, filename, folder_path, parsed_title, parsed_year, rel_path FROM items "
         "WHERE section='movie' AND meta_status='pending' ORDER BY id")
    rows = db.execute(q).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    print("pending movie rows:", len(rows), flush=True)
    done = 0
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(process_row, r): r for r in rows}
        for fut in cf.as_completed(futs):
            rid, out = fut.result()
            if out:
                sets = ", ".join(f"{k}=?" for k in out)
                db.execute(f"UPDATE items SET {sets}, updated_at=? WHERE id=?", (*out.values(),
                           time.strftime("%Y-%m-%dT%H:%M:%S"), rid))
                db.commit()
            done += 1
            if done % 25 == 0 or done == len(rows):
                ok = db.execute("SELECT COUNT(*) FROM items WHERE section='movie' AND meta_status='ok'").fetchone()[0]
                print(f"  {done}/{len(rows)} done, ok={ok}, {time.time()-t0:.0f}s", flush=True)
    for r in db.execute("SELECT meta_status, COUNT(*) FROM items WHERE section='movie' GROUP BY meta_status"):
        print(r)
    db.close()


if __name__ == "__main__":
    main()
