import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import match_tmdb as M

for q, y in [("Detective Chinatown 3", 2021), ("Bodies at Rest", 2019), ("i eat your pancreas", 2018),
             ("Jade Dynasty", 2019), ("White Snake", 2019), ("jai bhim", 2021), ("White Snake", None)]:
    r = M.search_movie(q, y)
    r2 = M.search_movie(q)
    print(q, y, "-> with year:", [(x["title"], x.get("original_title"), (x.get("release_date") or "")[:4], x.get("vote_count")) for x in r[:4]])
    print("       no year:", [(x["title"], x.get("original_title"), (x.get("release_date") or "")[:4]) for x in r2[:4]])
