import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
from parse_movie import clean_title, split_year, parse_movie_name
import match_tmdb as M

db = sqlite3.connect(C.DB_PATH)
cols = [r[1] for r in db.execute("PRAGMA table_info(items)")]
print("cols:", cols)
keys = [c for c in cols if c in ("id", "rel_path", "parsed_title", "parsed_year", "meta_status", "section", "mtime", "mtime_ns")]
rows = list(db.execute(f"SELECT {','.join(keys)} FROM items WHERE section='movie' AND meta_status='unmatched' ORDER BY rowid DESC LIMIT 34"))
print("new unmatched rows (last 34):", len(rows))
for r in rows:
    rel = r[keys.index("rel_path")]
    parts = rel.split("/")
    fn = parts[-1]
    folder = parts[-2] if len(parts) > 1 else ""
    pn = parse_movie_name(fn, folder, folder_is_show=False)
    print("\nROW", repr(r[keys.index("parsed_title")]), r[keys.index("parsed_year")], "|", rel[:110])
    print("   parse:", pn["title"], "|", pn["year"], "| cands:", pn["candidates"][:5])
    for q in pn["candidates"][:2]:
        try:
            res = M.search_movie(q, pn["year"])
        except Exception as e:  # noqa: BLE001
            res = []
            print("   ERR", e)
        out = [(x.get("title"), (x.get("release_date") or "")[:4]) for x in res[:4]]
        print("   q=", repr(q), "->", out)
db.close()
