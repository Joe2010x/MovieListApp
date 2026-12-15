"""Apply the movie parser to all movie rows and dump a TSV for inspection."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from parse_movie import parse_movie_name  # noqa: E402

db = sqlite3.connect(C.DB_PATH)
rows = db.execute("SELECT id, section, filename, folder_path FROM items WHERE section IN ('movie','tv') ORDER BY id").fetchall()
out = []
for i, section, fn, folder in rows:
    parts = folder.split("/")
    parent = parts[-1] if parts else ""
    gp = parts[-2] if len(parts) > 1 else ""
    p = parse_movie_name(fn, parent, gp)
    out.append((i, section, fn, folder, p["title"], p["alt_title"], p["year"] or "", p["source"], " | ".join(p["candidates"])))
    db.execute("UPDATE items SET parsed_title=?, parsed_year=?, folder_path=? WHERE id=?",
               (p["title"], p["year"], folder, i))
db.commit()
with open(C.DATA_DIR / "parse_debug.tsv", "w", encoding="utf-8") as f:
    for r in out:
        f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) + "\n")
print("parsed", len(out))
# print a random-ish spread
step = max(1, len(out) // 70)
for r in out[::step][:70]:
    print(f"{r[4]!r:60.60} | {r[6]:4} | {r[3][:50]!r:52.52} | {r[2][:60]}")
