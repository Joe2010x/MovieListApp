import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C
import match_tmdb as M

db = sqlite3.connect(C.DB_PATH)


def match_with_title(rel_like, forced_title):
    """Temporarily present `forced_title` as the folder so process_row searches that exact title."""
    rows = db.execute("SELECT id, filename, folder_path, rel_path FROM items WHERE rel_path LIKE ?", (rel_like,)).fetchall()
    for rid, fn, folder, rel in rows:
        old = folder
        clean_fn = forced_title + ".mp4"
        out = M.process_row((rid, clean_fn, forced_title, forced_title, None, rel))
        if out and out[1]:
            sets = ", ".join(f"{k}=?" for k in out[1])
            db.execute(f"UPDATE items SET {sets}, updated_at=? WHERE id=?", (*out[1].values(),
                       time.strftime("%Y-%m-%dT%H:%M:%S"), rid))
            print("FIXED", rid, out[1].get("meta_status"), out[1].get("matched_by"), "->", out[1].get("title"), out[1].get("year"))
        db.commit()


# 1) 冰川时代：巴克大冒险  -> TMDB 774825 (zh title verified via TMDB)
match_with_title("%冰川时代：巴克大冒险%", "冰川时代：巴克怀尔德的冒险之旅")
# 2) ambiguous "m5" inside 碟中谍 folder -> leave unmatched
cur = db.execute("UPDATE items SET meta_status='unmatched' WHERE section='movie' AND rel_path LIKE ?", ("%/m5[%",))
print("m5 rows set unmatched:", cur.rowcount)
db.commit()
for r in db.execute("SELECT meta_status, COUNT(*) FROM items WHERE section='movie' GROUP BY meta_status"):
    print(r)
db.close()
