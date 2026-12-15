"""Publish site/ to the NAS app dir (config.NAS_APP_DIR / MOVIE_APP_DIR)."""
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

SKIP_NAMES = {"TMDB", "tools"}


def main():
    dst_root = C.NAS_APP_DIR
    dst_root.mkdir(parents=True, exist_ok=True)
    copied = skipped = 0
    t0 = time.time()
    for src in C.SITE_DIR.rglob("*"):
        rel = src.relative_to(C.SITE_DIR)
        if rel.parts and rel.parts[0] in SKIP_NAMES:
            continue
        dst = dst_root / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        if dst.exists() and dst.stat().st_size == src.stat().st_size:
            skipped += 1
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    total_mb = sum(f.stat().st_size for f in dst_root.rglob("*") if f.is_file() and f.parts[-2] != "TMDB") / 1e6
    print(f"published to {dst_root}: copied {copied}, unchanged {skipped}, ~{total_mb:.0f} MB, {time.time()-t0:.0f}s")
    print("index:", dst_root / "index.html")


if __name__ == "__main__":
    main()
