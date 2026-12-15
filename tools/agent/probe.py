"""Optional ffprobe wrapper (degrades to a no-op when ffprobe is missing)."""
import json
import sqlite3
import subprocess
from pathlib import Path

from .common import C, now_iso


def _classify():
    """Reuse the playback-compatibility rules from scripts/probe_media.py."""
    try:
        from probe_media import classify  # type: ignore
        return classify
    except Exception:  # noqa: BLE001
        return None


def probe_file(full_path):
    """Return dict of probe_* + play_flags/play_note, or None if unavailable."""
    ffprobe = C.ffprobe_path()
    if not ffprobe:
        return None
    cmd = [str(ffprobe), "-v", "error", "-print_format", "json",
           "-show_entries",
           "format=format_name,duration:stream=codec_type,codec_name,pix_fmt,width,height",
           "-i", str(full_path)]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=40)
        if p.returncode != 0:
            return None
        j = json.loads(p.stdout.decode("utf-8", errors="replace") or "{}")
    except Exception:  # noqa: BLE001
        return None
    fmt = (j.get("format") or {}).get("format_name", "")
    dur = float((j.get("format") or {}).get("duration") or 0) or None
    streams = j.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
    flags, note, _codec = ("", "", "")
    fn = _classify()
    if fn:
        try:
            flags, note, _codec = fn(fmt, v.get("codec_name", ""), a.get("codec_name", ""),
                                     v.get("pix_fmt", ""), len(subs))
        except Exception:  # noqa: BLE001
            pass
    return {
        "probe_container": fmt, "probe_vcodec": v.get("codec_name", ""),
        "probe_acodec": a.get("codec_name", ""), "probe_pix_fmt": v.get("pix_fmt", ""),
        "probe_w": v.get("width"), "probe_h": v.get("height"), "probe_dur": dur,
        "probe_subs": len(subs), "play_flags": flags, "play_note": note,
    }


def probe_and_store(db, item_id, full_path, dry_run=False):
    out = probe_file(full_path)
    if not out or dry_run:
        return out
    cols = list(out.keys())
    db.execute(
        "UPDATE items SET " + ", ".join(f"{c}=?" for c in cols) + ", probed_at=? WHERE id=?",
        (*[out[c] for c in cols], now_iso(), item_id),
    )
    return out
