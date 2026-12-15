import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
from parse_movie import clean_title, split_year, parse_movie_name
import match_tmdb as M

for s in ["Godzilla x Kong The New Empire 2024 1080p AMZN WEB-DL DDP5 1 H 264-FLUX", "Dual.2022.1080p.WEBRip.DD5.1.x264-NOGRP", "F1 电影", "地球特派员 HD粤语风格", "惊天魔盗团3 修正"]:
    c = clean_title(s)
    print("CLEAN", repr(s[:40]), "->", repr(c), split_year(c))

db = sqlite3.connect(C.DB_PATH)
rows = db.execute("SELECT id, filename, folder_path, parsed_title, parsed_year, rel_path FROM items WHERE section='movie' AND meta_status='unmatched'").fetchall()
print("unmatched rows:", len(rows))
hits = 0
for rid, fn, folder, pt, py, rel in rows:
    if M.EPISODE_RE.search(fn) or M.EPISODE_RE.search((folder or "").split("/")[-1]):
        continue
    stem = fn.rsplit(".", 1)[0].lower()
    if any(k in stem for k in ("sample", "trailer", "extras", "featurette", "interview")) or "预告" in fn or "花絮" in fn:
        continue
    parts = (folder or "").split("/")
    p = parse_movie_name(fn, parts[-1] if parts else "", parts[-2] if len(parts) > 1 else "")
    queries = []
    for q in p["candidates"] + ([pt] if pt else []):
        q = (q or "").strip()
        if q and q not in queries:
            queries.append(q)
    queries = [q for q in queries if len(M.norm(q)) >= 2 and not M.is_stop_query(q)][:6]
    year = py or p["year"]
    if not queries:
        continue
    cand, score, s0, by = M.pick_best(queries, year)
    if not cand:
        continue
    cy = None
    rd0 = cand.get("release_date") or ""
    if len(rd0) >= 4 and rd0[:4].isdigit():
        cy = int(rd0[:4])
    bad_year = bool(year and cy and abs(year - cy) >= 3)
    if score >= 0.62 and s0 >= 0.72 and not bad_year:
        hits += 1
        print(f"WOULD MATCH score={score:.2f} s0={s0:.2f} q={by!r} yr={year} -> id={cand['id']} {cand.get('title')} / {cand.get('original_title')} ({cy}) | {rel[:80]}")
print("would-match:", hits)
db.close()
