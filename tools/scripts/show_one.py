import sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

db = sqlite3.connect(C.DB_PATH)
r = db.execute("""SELECT title, original_title, year, rating, votes, runtime, genres, language, country, overview,
                         director, cast_json, poster, backdrop FROM items
                  WHERE section='movie' AND meta_status='ok' AND title LIKE '%沙丘%' LIMIT 1""").fetchone()
for k, v in zip(["title","original_title","year","rating","votes","runtime","genres","language","country","overview","director","cast","poster","backdrop"], r or []):
    print(k, ":", str(v)[:180])
print()
for r in db.execute("""SELECT title, year, rating, runtime, language, parsed_title, match_score FROM items
                       WHERE section='movie' AND meta_status='ok' ORDER BY random() LIMIT 12"""):
    print(r)
