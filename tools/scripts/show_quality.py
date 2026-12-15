import sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

db = sqlite3.connect(C.DB_PATH)
print("== top rated (potential bad matches) ==")
for r in db.execute("""SELECT title, year, rating, votes, parsed_title, parsed_year, match_score FROM items
                       WHERE section='movie' AND meta_status='ok' ORDER BY rating DESC, votes DESC LIMIT 20"""):
    print(f"{r[0][:26]:28.28} {r[1]} {r[2]} ({r[3]}) <- {str(r[4])[:34]:36.36} {r[5]} s={r[6]}")
print("== lowest score ok ==")
for r in db.execute("""SELECT title, year, rating, votes, parsed_title, parsed_year, match_score FROM items
                       WHERE section='movie' AND meta_status='ok' ORDER BY match_score ASC LIMIT 25"""):
    print(f"{r[0][:26]:28.28} {r[1]} {r[2]} ({r[3]}) <- {str(r[4])[:34]:36.36} {r[5]} s={r[6]}")
