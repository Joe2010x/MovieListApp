"""Create a small, fully synthetic demo catalogue (no real titles, paths or images).

Usage: python seed_demo.py [--data-dir DIR]
"""
import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS_DIR = HERE.parents[0]
ROOT = HERE.parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from agent.db import connect, init  # noqa: E402

GENRES_POOL = ["剧情", "科幻", "动画", "冒险", "喜剧", "悬疑", "动作", "纪录片", "家庭", "奇幻"]
LANGS = ["zh", "en", "ja", "ko"]
COUNTRIES = {"zh": ["China"], "en": ["United States"], "ja": ["Japan"], "ko": ["South Korea"]}
PLAY = ["all", "desk", "none"]


def _row(section, idx, title, year, lang, rating, runtime, genres, play, res, size, trailer, subs):
    ext = "mp4" if play == "all" else ("mkv" if play == "desk" else "rmvb")
    fn = f"{title} ({year}) {res}.{ext}"
    rel = f"{'电影' if section == 'movie' else '剧集'}/{title}/{fn}"
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    return {
        "section": section,
        "category": "",
        "rel_path": rel,
        "filename": fn,
        "folder_path": str(Path(rel).parent).replace("\\", "/"),
        "size": size,
        "parsed_title": title,
        "parsed_year": year,
        "code": "",
        "meta_status": "ok" if idx % 7 else "unmatched",
        "match_score": 1.0,
        "matched_by": "demo",
        "tmdb_id": 900000 + idx if idx % 7 else None,
        "title": title,
        "original_title": "Demo Title %02d" % idx,
        "year": year,
        "release_date": f"{year}-01-01",
        "rating": rating,
        "votes": 120 * idx,
        "runtime": runtime,
        "genres": json.dumps(genres, ensure_ascii=False),
        "language": lang,
        "country": json.dumps(COUNTRIES.get(lang, []), ensure_ascii=False),
        "overview": "示例简介：这是一条完全虚构的演示数据，用于展示影视库界面与播放模块。",
        "director": "演示导演",
        "cast_json": json.dumps([["演示演员 A", "角色 A"], ["演示演员 B", "角色 B"]], ensure_ascii=False),
        "poster": "",
        "backdrop": "",
        "trailer_url": trailer,
        "sub_paths": json.dumps(subs, ensure_ascii=False),
        "fingerprint": "",
        "meta_status_extra": "",
        "added_at": now,
        "searched_at": now,
        "updated_at": now,
        "tags": "[]",
        "watched": 0,
        "note": "",
        "probe_container": "mov,mp4" if ext == "mp4" else "matroska",
        "probe_vcodec": "h264" if play != "desk" else "hevc",
        "probe_acodec": "aac" if play != "none" else "dts",
        "probe_pix_fmt": "yuv420p",
        "probe_w": 1920,
        "probe_h": 1080,
        "probe_dur": runtime * 60,
        "probe_subs": len(subs),
        "play_flags": play,
        "play_note": {"all": "H.264 · AAC", "desk": "HEVC · AAC · iPhone/iPad 不能播（MKV 容器）",
                      "none": "RMVB · DTS 音轨 · 浏览器不能直接播"}[play],
        "probed_at": now,
    }


def build_demo_rows():
    titles = ["星际回声", "山城旧事", "霓虹港湾", "雪原信使", "时间的褶皱", "深海图书馆",
              "云端花园", "第七个夏天", "纸飞机计划", "北纬三十度", "微光之城", "环形街道",
              "雨季来客", "像素森林", "风之档案", "午夜面包店"]
    rows = []
    for i, t in enumerate(titles, 1):
        lang = LANGS[i % len(LANGS)]
        genres = [GENRES_POOL[i % len(GENRES_POOL)], GENRES_POOL[(i * 3) % len(GENRES_POOL)]]
        genres = list(dict.fromkeys(genres))
        play = PLAY[i % len(PLAY)]
        res = ["1080p", "4K", "720p"][i % 3]
        trailer = "https://example.com/trailer/%02d" % i if i in (1, 5) else ""
        subs = ["Demo Movie %02d.chs.srt" % i] if i % 4 == 0 else []
        rows.append(_row("movie", i, t, 2015 + (i % 10), lang, round(6.0 + (i % 5) * 0.7, 1),
                         95 + i * 3, genres, play, res, (1 + i % 5) * 1024 ** 3 + i * 1234567,
                         trailer, subs))
    for i, t in enumerate(["示例剧集 甲", "示例剧集 乙"], 1):
        rows.append(_row("tv", 100 + i, t, 2020 + i, "zh", 7.5, 45, ["剧情"], "all", "1080p",
                         800 * 1024 ** 2, "", []))
    return rows


def create_demo_db(data_dir, reset=True):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "library.sqlite"
    if reset and db_path.exists():
        db_path.unlink()
    db = connect(db_path)
    init(db)
    rows = build_demo_rows()
    for r in rows:
        r.pop("meta_status_extra", None)
        cols = list(r.keys())
        db.execute(
            "INSERT INTO items (" + ", ".join(cols) + ") VALUES (" + ",".join("?" for _ in cols) + ")",
            [r[c] for c in cols],
        )
    db.commit()
    n = db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    db.close()
    print(f"demo catalogue: {n} rows -> {db_path}")
    return db_path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(Path(__file__).resolve().parents[2] / "data"))
    args = ap.parse_args(argv)
    create_demo_db(args.data_dir)


if __name__ == "__main__":
    main()
