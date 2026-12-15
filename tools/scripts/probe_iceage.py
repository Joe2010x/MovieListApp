import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import match_tmdb as M

for q, lang in [("冰川时代：巴克大冒险", "zh-CN"), ("Ice Age: Adventures of Buck Wild", "en-US"), ("冰川时代：巴克大冒险", "en-US")]:
    print("==", q, lang)
    for c in M.search_movie(q, None, lang)[:8]:
        print("  ", c["id"], "|", c.get("title"), "|", c.get("original_title"), "|", (c.get("release_date") or "")[:4])
for mid in (425, 774741):
    d = M.fetch_details(mid)
    print("details", mid, d.get("title") if d else None, "|", d.get("original_title") if d else None, "|", (d.get("release_date") or "") if d else None)
