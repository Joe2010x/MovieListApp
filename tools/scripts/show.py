"""Print matched rows for review: python show.py [limit]"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

limit = int(sys.argv[1]) if len(sys.argv) > 1 else 45
status = sys.argv[2] if len(sys.argv) > 2 else None
db = sqlite3.connect(C.DB_PATH)
sql = "SELECT parsed_title, parsed_year, match_score, title, year, meta_status, matched_by FROM items WHERE section='movie'"
args = ()
if status:
    sql += " AND meta_status=?"
    args = (status,)
sql += " ORDER BY updated_at DESC, id DESC LIMIT ?"
for r in db.execute(sql, (*args, limit)):
    print(f"{str(r[0])[:30]:32.32} {str(r[1]):4} -> {str(r[3])[:32]:34.34} {str(r[4]):4} s={r[2]} {r[5]} [{str(r[6])[:24]}]")
print(dict(db.execute("SELECT meta_status, COUNT(*) FROM items WHERE section='movie' GROUP BY meta_status").fetchall()))
