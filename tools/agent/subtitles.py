"""Subtitle discovery: sidecar files and optional OpenSubtitles lookup."""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from .common import C

SUB_DIR_NAMES = {"subs", "subtitles", "sub", "字幕", "subtitle"}


def _rel_or_name(path: Path, base_hint=None):
    for base in (base_hint, C.NAS_ROOT, C.LIBRARY_ROOT):
        if base and str(base) not in ("", "."):
            try:
                return path.resolve().relative_to(Path(base).resolve()).as_posix()
            except Exception:  # noqa: BLE001
                continue
    return path.name


def find_sidecars(video_path, base_hint=None):
    """Find subtitle files sitting next to the video (same stem or *.<lang>.srt)."""
    video = Path(video_path)
    stem = video.stem
    out = []
    try:
        siblings = list(video.parent.iterdir())
    except OSError:
        return out
    for f in siblings:
        if not f.is_file():
            continue
        if f.suffix.lower() in C.SUBTITLE_EXTS and f.stem.startswith(stem):
            out.append(_rel_or_name(f, base_hint))
    for d in siblings:
        if not d.is_dir() or d.name.lower() not in SUB_DIR_NAMES:
            continue
        try:
            for f in d.iterdir():
                if f.is_file() and f.suffix.lower() in C.SUBTITLE_EXTS and f.stem.startswith(stem):
                    out.append(_rel_or_name(f, base_hint))
        except OSError:
            continue
    return sorted(set(out))


def _opensub_headers():
    key = os.environ.get("OPENSUB_API_KEY", "").strip()
    if not key:
        return None
    return {"Api-Key": key, "User-Agent": "MovieListApp/1.0", "Content-Type": "application/json"}


def fetch_opensubtitles(video_path, title, year=None, languages="zh,en"):
    """Best-effort OpenSubtitles REST lookup. Returns list of saved paths (or [])."""
    headers = _opensub_headers()
    if not headers or not title:
        return []
    video = Path(video_path)
    try:
        q = urllib.parse.urlencode({
            "query": title, "languages": languages, "order_by": "download_count",
        })
        req = urllib.request.Request("https://api.opensubtitles.com/api/v1/subtitles?" + q, headers=headers)
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
        results = data.get("data") or []
        if not results:
            return []
        attrs = results[0].get("attributes") or {}
        file_id = next((f.get("file_id") for f in (attrs.get("files") or []) if f.get("file_id")), None)
        if not file_id:
            return []
        payload = json.dumps({"file_id": file_id, "sub_format": "srt"}).encode("utf-8")
        req2 = urllib.request.Request("https://api.opensubtitles.com/api/v1/download",
                                      data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req2, timeout=15) as resp2:
            link = (json.loads(resp2.read().decode("utf-8", errors="replace") or "{}")).get("link")
        if not link:
            return []
        lang = (attrs.get("language") or "und").lower()
        dest = video.with_name(video.stem + "." + lang + ".srt")
        if dest.exists():
            return [dest.name]
        with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "MovieListApp/1.0"}),
                                    timeout=20) as resp3:
            dest.write_bytes(resp3.read())
        return [dest.name]
    except Exception:  # noqa: BLE001
        return []
