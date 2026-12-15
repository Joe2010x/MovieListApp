"""Classify a video file into movie / tv / unknown using its name and folders."""
import re
from pathlib import Path

from .common import C, clean_title, parse_movie_name

SXXEXX = re.compile(r"(?i)S(\d{1,2})\s*E(\d{1,3})")
SEASON_DIR = re.compile(r"(?i)^(?:season[\s._]*\d{1,2}|s\d{1,2})$")
EP_CN = re.compile(r"第\s*\d{1,3}\s*[集话]|全\s*\d+\s*集")
SHOW_SEASON_TAIL = re.compile(r"(?i)\s+(?:s|season)\s*\d{1,2}\s*$")
BAD_NAMES = {"movie", "movies", "film", "films", "tv", "video", "videos", "new", "downloads",
             "complete", "incomplete", "incoming", "temp", "tmp", "sorted", "media"}
CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
VIDEO_JUNK = re.compile(r"(?i)^(sample|trailer|teaser|preview)")


def sanitize_name(seg: str) -> str:
    seg = re.sub(r"[\x00-\x1f\x7f\uf000-\uf8ff\u200b-\u200f\u2028-\u202f]", "", seg or "")
    seg = re.sub(r'[<>:"/\\|?*]', " ", seg)
    seg = seg.replace("  ", " ").strip().rstrip(".")
    return seg[:120] or "未命名"


def norm_show(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (s or "").lower())


def _sensible_show(name: str) -> bool:
    n = norm_show(name)
    return len(n) >= 2 and n.lower() not in BAD_NAMES


def _detect_tv(filename: str, dirs):
    """Return (show, season) or None."""
    segs = list(dirs)
    m = SXXEXX.search(filename) or SXXEXX.search("/".join(segs[-2:]) if segs else "")
    has_season_dir = any(SEASON_DIR.match(s) for s in segs[-3:])
    ep_cn = EP_CN.search(filename)
    cn_season_ep = re.search(r"第[二三四五六七八九十\d]+季\s*\d{1,3}\.mp4$", filename)
    if not (m or has_season_dir or ep_cn or cn_season_ep):
        return None
    season = int(m.group(1)) if m else None
    show = None
    if m and segs:
        for idx in range(len(segs) - 1, -1, -1):
            if SEASON_DIR.match(segs[idx]):
                if idx > 0 and _sensible_show(segs[idx - 1]):
                    show = clean_title(segs[idx - 1])
                break
    if not show:
        stem = filename
        if m:
            stem = stem[:m.start()]
        elif ep_cn:
            stem = stem[:ep_cn.start()]
        else:
            stem = re.sub(r"(?i)\s*(第[二三四五六七八九十\d]+季)?\s*\d{1,3}\.mp4$", "", stem)
        show = clean_title(stem)
        if not _sensible_show(show) and segs:
            show = clean_title(segs[-1])
        if not _sensible_show(show):
            show = "未命名剧集"
    if season is None:
        for s in reversed(list(dirs)[-3:]):
            ms = re.fullmatch(r"(?i)season[\s._]*(\d{1,2})", s) or re.search(r"(?i)^s(\d{1,2})$", s)
            if ms:
                season = int(ms.group(1))
                break
    if season is None:
        season = 1
    show = SHOW_SEASON_TAIL.sub("", show or "").strip() or show
    return show, season


def classify_file(filename: str, dirs=()):
    """Return dict: section, title, year, show, season, source."""
    stem = Path(filename).stem
    if VIDEO_JUNK.match(stem):
        return {"section": "unknown", "title": clean_title(stem), "year": None,
                "show": "", "season": None, "source": "junk"}
    tv = _detect_tv(filename, dirs)
    if tv:
        show, season = tv
        return {"section": "tv", "title": show, "year": None, "show": show,
                "season": season, "source": "tv"}
    parent = dirs[-1] if len(dirs) >= 1 else ""
    grand = dirs[-2] if len(dirs) >= 2 else ""
    parsed = parse_movie_name(stem, parent, grand)
    title = parsed.get("title") or ""
    if not norm_show(title):
        return {"section": "unknown", "title": clean_title(stem) or stem, "year": parsed.get("year"),
                "show": "", "season": None, "source": "empty"}
    return {"section": "movie", "title": title, "year": parsed.get("year"),
            "show": "", "season": None, "source": parsed.get("source", "file")}


def _bucket_letter(name: str) -> str:
    ch = (name or "").strip()[:1]
    if not ch or ch.isdigit() or not ch.isascii() or not ch.isalpha():
        return "数字与中文"
    u = ch.upper()
    return "A-F" if u <= "F" else ("G-M" if u <= "M" else "N-Z")


def dest_rel(info, filename: str) -> str:
    """Relative destination path (posix) under the library root."""
    fn = sanitize_name(filename)
    section = info.get("section")
    if section == "movie":
        title = sanitize_name(info.get("title") or Path(filename).stem)[:90]
        return f"{C.SECTION_ROOTS['movie']}/{title}/{fn}"
    if section == "tv":
        show = sanitize_name(info.get("show") or info.get("title") or "未命名剧集")[:90]
        season = int(info.get("season") or 1)
        return f"{C.SECTION_ROOTS['tv']}/{show}/Season {season:02d}/{fn}"
    title = sanitize_name(Path(filename).stem)[:80]
    return f"{C.UNKNOWN_FOLDER}/{_bucket_letter(title)}/{fn}"
