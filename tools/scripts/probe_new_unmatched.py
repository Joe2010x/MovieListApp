import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
from parse_movie import clean_title, split_year, parse_movie_name
import match_tmdb as M

db = sqlite3.connect(C.DB_PATH)

# 1) how do a few tricky names clean up?
samples = [
    "Godzilla x Kong The New Empire 2024 1080p AMZN WEB-DL DDP5 1 H 264-FLUX",
    "Dual.2022.1080p.WEBRip.DD5.1.x264-NOGRP",
    "F1 电影",
    "1080p  长清湖",
    "All univers at once",
    "Unchartered",
]
for s in samples:
    c = clean_title(s)
    t, y = split_year(c)
    print("CLEAN", repr(s[:50]), "->", repr(c), "| title", repr(t), "year", y)

# 2) new unmatched movie rows -> print what TMDB returns for their queries
rows = list(db.execute("SELECT id, rel_path, parsed_title, parsed_year FROM items WHERE section='movie' AND meta_status='unmatched' AND mtime > strftime('%s','2026-12-14 20:00:00')"))
print("new unmatched rows:", len(rows))
for rid, rel, pt, py in rows:
    r = db.execute("SELECT parsed_title, parsed_year, candidates FROM items WHERE id=?", (rid,)).fetchone()
    fn = rel.split("/")[-1]
    pn = parse_movie_name(fn, rel.split("/")[-2] if "/" in rel else "", folder_is_show=False)
    print("\nROW", pt, py, "|", rel[:100])
    print("   parse:", pn["title"], pn["year"], "cands:", pn["candidates"][:6])
    for q in pn["candidates"][:3]:
        try:
            res = M.search_movie(q, pn["year"])
        except Exception as e:  # noqa: BLE001
            res = []
            print("   ERR", e)
        out = [(x.get("title"), (x.get("release_date") or "")[:4], round(x.get("vote_average", 0), 1)) for x in res[:4]]
        print("   q=", repr(q), "->", out)
db.close()
