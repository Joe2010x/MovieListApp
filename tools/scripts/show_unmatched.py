import sqlite3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

db = sqlite3.connect(C.DB_PATH)
rows = db.execute("""SELECT parsed_title, parsed_year, match_score, filename, folder_path, rel_path
                     FROM items WHERE section='movie' AND meta_status='unmatched' ORDER BY parsed_title""").fetchall()
print("unmatched:", len(rows))
for r in rows[:int(sys.argv[1]) if len(sys.argv) > 1 else 400]:
    print(f"{str(r[0])[:40]:42.42} | {str(r[1]):4} | {r[2]} | {r[3][:55]}")
