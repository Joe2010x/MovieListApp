import sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

db = sqlite3.connect(C.DB_PATH)
rows = db.execute("""SELECT title, year, rating, votes, parsed_title, parsed_year, match_score, filename
                     FROM items WHERE section='movie' AND meta_status='ok' AND match_score < 0.93
                     ORDER BY match_score""").fetchall()
print("count:", len(rows))
for r in rows:
    print(f"{r[6]:.3f} | {r[0][:24]:26.26} {str(r[1]):4} <- {str(r[4])[:30]:32.32} {str(r[5]):4} | {r[7][:40]}")
