"""TMDB client (optional, env credentials) with on-disk cache."""
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .common import C

API = "https://api.themoviedb.org/3"
LANG = "zh-CN"
CACHE_TTL_DAYS = 7


def _creds():
    return C.load_tmdb_creds()


def norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (s or "").lower())


def _cache_path(key: str) -> Path:
    C.TMDB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return C.TMDB_CACHE_DIR / (hashlib.md5(key.encode("utf-8")).hexdigest() + ".json")


def tmdb_get(path, params=None, cache=True):
    """GET a TMDB API path. Returns parsed JSON or None (never raises)."""
    tok, key = _creds()
    params = dict(params or {})
    cache_key = "get:" + path + "?" + urllib.parse.urlencode(sorted(params.items()))
    cp = _cache_path(cache_key)
    if cache and cp.exists() and time.time() - cp.stat().st_mtime < CACHE_TTL_DAYS * 86400:
        try:
            return json.loads(cp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    if not (tok or key):
        return None
    if key and not tok:
        params["api_key"] = key
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {"Accept": "application/json", "User-Agent": "MovieListApp/1.0"}
    if tok:
        headers["Authorization"] = "Bearer " + tok
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
    except Exception:  # noqa: BLE001
        return None
    if cache:
        try:
            cp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return data


def search_movie(title, year=None):
    params = {"query": title, "language": LANG, "include_adult": "false", "page": 1}
    if year:
        params["year"] = int(year)
    data = tmdb_get("/search/movie", params)
    return (data or {}).get("results") or []


def score_result(item, title, year=None):
    names = [norm_title(item.get("title")), norm_title(item.get("original_title"))]
    nt = norm_title(title)
    if not nt:
        return 0.0
    if nt in names:
        sim = 1.0
    elif any(nt and (nt in n or n in nt) and min(len(nt), len(n)) >= 3 for n in names if n):
        sim = 0.7
    else:
        sim = 0.25
    score = sim
    rel = (item.get("release_date") or "")[:4]
    if year and rel.isdigit():
        delta = abs(int(rel) - int(year))
        score += 0.2 if delta == 0 else (0.05 if delta == 1 else -0.1)
    elif rel.isdigit():
        score += 0.0
    votes = item.get("vote_count") or 0
    if votes >= 50:
        score += 0.05
    return round(score, 3)


def pick_best(results, title, year=None, threshold=0.65):
    best, best_score = None, 0.0
    for r in results or []:
        s = score_result(r, title, year)
        if s > best_score:
            best, best_score = r, s
    if best is None or best_score < threshold:
        return None, best_score
    return best, best_score


def fetch_details(tmdb_id, kind="movie"):
    return tmdb_get(f"/{kind}/{int(tmdb_id)}", {
        "language": LANG, "append_to_response": "videos,credits",
    })


def extract_details(det: dict, kind="movie") -> dict:
    """Flatten a TMDB details payload into catalogue columns."""
    credits = det.get("credits") or {}
    crew = credits.get("crew") or []
    cast = credits.get("cast") or []
    director = " / ".join(c.get("name", "") for c in crew if c.get("job") == "Director" and c.get("name"))
    trailer = ""
    for v in ((det.get("videos") or {}).get("results") or []):
        if v.get("site") == "YouTube" and (v.get("type") or "").lower() == "trailer":
            trailer = "https://www.youtube.com/watch?v=" + str(v.get("key"))
            break
    date = det.get("release_date") or det.get("first_air_date") or ""
    return {
        "tmdb_id": det.get("id"),
        "title": det.get("title") or det.get("name") or "",
        "original_title": det.get("original_title") or det.get("original_name") or "",
        "year": int(date[:4]) if date[:4].isdigit() else None,
        "release_date": date,
        "rating": round(float(det.get("vote_average") or 0), 1) or None,
        "votes": int(det.get("vote_count") or 0),
        "runtime": int(det.get("runtime") or (det.get("episode_run_time") or [0])[0] or 0) or None,
        "genres": [g.get("name") for g in (det.get("genres") or []) if g.get("name")],
        "language": det.get("original_language") or "",
        "country": [c.get("name") for c in (det.get("production_countries") or []) if c.get("name")],
        "overview": det.get("overview") or "",
        "director": director,
        "cast_json": [[c.get("name", ""), c.get("character", "")] for c in cast[:12]],
        "poster_path": det.get("poster_path") or "",
        "backdrop_path": det.get("backdrop_path") or "",
        "trailer_url": trailer,
    }


def download_image(url, dest: Path):
    """Download an image if it does not exist yet and is non-trivial. Returns bool."""
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.stat().st_size > 1000:
            return True
        req = urllib.request.Request(url, headers={"User-Agent": "MovieListApp/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        if not data or len(data) < 1000:
            return False
        dest.write_bytes(data)
        return True
    except Exception:  # noqa: BLE001
        return False
