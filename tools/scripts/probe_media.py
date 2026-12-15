"""ffprobe every catalogued video (header read only) and compute browser-playback flags.

play_flags: 'all'  = Chrome/Edge/Firefox desktop AND iPhone/iPad Safari can play
            'desk' = desktop browsers only (e.g. MKV container) — iPhone/iPad cannot
            'none' = browser cannot play natively (HEVC-10bit/HDR? , DTS/AC3 audio, RMVB/AVI...)
"""
import argparse
import concurrent.futures as cf
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

FFPROBE = C.ffprobe_path()

NEW_COLS = [
    ("probe_container", "TEXT"), ("probe_vcodec", "TEXT"), ("probe_acodec", "TEXT"),
    ("probe_pix_fmt", "TEXT"), ("probe_w", "INTEGER"), ("probe_h", "INTEGER"),
    ("probe_dur", "REAL"), ("probe_subs", "INTEGER"), ("play_flags", "TEXT"), ("play_note", "TEXT"),
    ("probed_at", "TEXT"),
]

MP4_FAM = {"mov", "mp4", "m4a", "3gp", "3g2", "mj2"}
WEBM_FAM = {"webm"}
MKV_FAM = {"matroska"}
AAC_OK = {"aac", "mp3"}
DESK_AUDIO_OK = {"aac", "mp3", "opus", "vorbis", "flac"}
IOS_VIDEO = {"h264", "hevc"}
DESK_VIDEO = {"h264", "vp8", "vp9", "av1"}
IOS_AUDIO = {"aac", "mp3"}


def ensure_cols(db):
    have = {r[1] for r in db.execute("PRAGMA table_info(items)")}
    for name, typ in NEW_COLS:
        if name not in have:
            db.execute(f"ALTER TABLE items ADD COLUMN {name} {typ}")
    db.commit()


def to_unc(rel_path: str) -> str:
    if C.NAS_ROOT and (C.NAS_ROOT / rel_path).exists():
        return str(C.NAS_ROOT / rel_path)
    if C.NAS_HOST:
        share = os.environ.get("MOVIE_NAS_SHARE", "Movie")
        return "\\\\" + C.NAS_HOST + "\\" + share + "\\" + rel_path.replace("/", "\\")
    return rel_path


def classify(container: str, vcodec: str, acodec: str, pix: str, n_subs: int):
    """Return (flags, note)."""
    fams = set((container or "").lower().replace(" ", "").split(","))
    is_mp4 = bool(fams & MP4_FAM) and "matroska" not in fams
    is_webm = bool(fams & WEBM_FAM)
    is_mkv = bool(fams & MKV_FAM)
    vc = (vcodec or "").lower()
    ac = (acodec or "").lower() or "none"
    pix = (pix or "").lower()
    tenbit = "10" in pix or "12" in pix or "hi10" in pix or "9le" in pix or "p010" in pix
    bits = []
    if vc:
        bits.append({"h264": "H.264", "hevc": "HEVC", "vp9": "VP9", "av1": "AV1", "vp8": "VP8",
                     "mpeg4": "MPEG-4", "rv40": "RealVideo", "wmv3": "WMV3", "vc1": "VC-1"}.get(vc, vc))
    if tenbit:
        bits.append("10bit")
    if ac and ac != "none":
        bits.append({"aac": "AAC", "mp3": "MP3", "ac3": "AC3", "eac3": "EAC3", "dts": "DTS", "truehd": "TrueHD",
                     "opus": "Opus", "vorbis": "Vorbis", "flac": "FLAC", "pcm_s16le": "PCM"}.get(ac, ac))
    if n_subs:
        bits.append("内嵌字幕×%d" % n_subs)
    codec_txt = " · ".join(bits) if bits else ""

    # --- iPhone / iPad (Safari): mp4/mov container, h264/hevc 8bit, aac/mp3 ---
    ios_video_ok = vc in ({"h264"} if tenbit else IOS_VIDEO)
    ios_ok = is_mp4 and ios_video_ok and (ac in IOS_AUDIO or ac == "none")
    # --- desktop browsers (Chrome/Edge/Firefox) ---
    desk_ok = (
        (is_mp4 or is_webm or is_mkv)
        and ((vc in ({"h264"} if tenbit else DESK_VIDEO)) or (is_mp4 and vc == "hevc" and not tenbit))
        and (ac in DESK_AUDIO_OK or ac == "none")
        and (not tenbit or is_mp4 or is_webm or is_mkv)
    )
    if is_mp4 and vc == "hevc":
        desk_ok = desk_ok and not tenbit  # chrome HEVC only on some systems; treat as not guaranteed

    if ios_ok and desk_ok:
        flags = "all"
        note = codec_txt
    elif desk_ok and not ios_ok:
        flags = "desk"
        note = codec_txt + (" · iPhone/iPad 不能播（MKV 容器）" if is_mkv else " · iPhone/iPad 不能播")
    elif ios_ok and not desk_ok:
        flags = "all"
        note = codec_txt
    else:
        flags = "none"
        reasons = []
        if vc and (vc not in DESK_VIDEO and not (vc == "hevc")):
            reasons.append("视频编码 %s" % bits[0])
        elif tenbit:
            reasons.append("10bit/HDR")
        elif vc == "hevc":
            reasons.append("HEVC")
        if ac not in DESK_AUDIO_OK and ac != "none":
            reasons.append("%s 音轨" % ac.upper())
        if not (is_mp4 or is_webm or is_mkv):
            reasons.append("容器 %s" % container)
        note = (codec_txt + " · ") if codec_txt else ""
        note += "浏览器不能直接播" + ("：" + "、".join(reasons) if reasons else "")
    return flags, note, codec_txt


def probe_one(args):
    rid, rel_path = args
    if not FFPROBE:
        return {"id": rid, "ok": False, "skipped": "ffprobe not installed"}
    cmd = [str(FFPROBE), "-v", "error", "-print_format", "json",
           "-show_entries", "format=format_name,duration:stream=codec_type,codec_name,pix_fmt,width,height",
           "-i", to_unc(rel_path)]
    out = {"id": rid, "ok": False}
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=40)
        if p.returncode != 0:
            return out
        j = json.loads(p.stdout.decode("utf-8", errors="replace") or "{}")
        fmt = (j.get("format") or {}).get("format_name", "")
        dur = float((j.get("format") or {}).get("duration") or 0) or None
        v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
        auds = [s for s in j.get("streams", []) if s.get("codec_type") == "audio"]
        a = auds[0] if auds else {}
        subs = [s for s in j.get("streams", []) if s.get("codec_type") == "subtitle"]
        flags, note, codec_txt = classify(fmt, v.get("codec_name", ""), a.get("codec_name", ""),
                                          v.get("pix_fmt", ""), len(subs))
        out = {"id": rid, "ok": True, "probe_container": fmt, "probe_vcodec": v.get("codec_name", ""),
               "probe_acodec": a.get("codec_name", ""), "probe_pix_fmt": v.get("pix_fmt", ""),
               "probe_w": v.get("width"), "probe_h": v.get("height"), "probe_dur": dur,
               "probe_subs": len(subs), "play_flags": flags, "play_note": note}
    except Exception:  # noqa: BLE001
        pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    db = sqlite3.connect(C.DB_PATH, check_same_thread=False)
    ensure_cols(db)
    where = "" if args.force else " AND (probed_at IS NULL OR probed_at='')"
    rows = db.execute("SELECT id, rel_path FROM items WHERE section IN ('movie','tv') "
                      "AND meta_status NOT IN ('episode','skip')" + where).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    print("to probe:", len(rows), flush=True)
    t0 = time.time()
    done = ok = 0
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for out in ex.map(probe_one, rows):
            done += 1
            if out.get("ok"):
                ok += 1
                cols = [k for k in out if k not in ("id", "ok")]
                db.execute("UPDATE items SET " + ", ".join(f"{c}=?" for c in cols) + ", probed_at=? WHERE id=?",
                           (*[out[c] for c in cols], time.strftime("%Y-%m-%dT%H:%M:%S"), out["id"]))
            else:
                db.execute("UPDATE items SET probed_at=?, play_flags='none', play_note='无法读取文件头' WHERE id=?",
                           (time.strftime("%Y-%m-%dT%H:%M:%S"), out["id"]))
            if done % 50 == 0:
                db.commit()
                print(f"  {done}/{len(rows)} ok={ok} {time.time()-t0:.0f}s", flush=True)
    db.commit()
    for r in db.execute("SELECT play_flags, COUNT(*) FROM items WHERE probed_at IS NOT NULL AND probed_at<>'' GROUP BY play_flags"):
        print(r)
    db.close()


if __name__ == "__main__":
    main()
