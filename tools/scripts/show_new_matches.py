import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

db = sqlite3.connect(C.DB_PATH)
print("== rows updated in last 20 min, now ok ==")
for r in db.execute("SELECT parsed_title, parsed_year, title, original_title, year, tmdb_id, match_score, matched_by, rel_path FROM items WHERE section='movie' AND meta_status='ok' AND updated_at >= datetime('now','-25 minutes','localtime') ORDER BY parsed_title"):
    print(f"{r[0]!r} | {r[1]} -> {r[2]} / {r[3]} ({r[4]}) id={r[5]} s={r[6]} by={r[7]!r} | {r[8][:80]}")
print("== status ==")
for r in db.execute("SELECT meta_status, COUNT(*) FROM items WHERE section='movie' GROUP BY meta_status"):
    print(r)
db.close()
