"""Build a clean, shareable dist/ folder: no secrets, no third-party assets, demo data.

Usage: python sanitize_dist.py [--out DIR]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

FORBIDDEN = [
    r"192\.168\.\d{1,3}\.\d{1,3}",
    r"/Volumes/Movie",
    r"/Users/[A-Za-z0-9._-]+",
    r"[A-Za-z]:\\Users\\",
    r"D:/MovieListApp",
    r"E:\\incoming",
    r"\bhermes\b",
    r"javbus|eporner",
    r"vault-data|VAULT_HASH|secretDot",
    r"actress|女优|女優",
    r"eyJ[A-Za-z0-9_-]{20,}",
    r"\b[0-9a-f]{32}\b",
]
SKIP_COPY = {"__pycache__", ".DS_Store", "library.sqlite", "dist"}


def _copy_tree(src: Path, dst: Path):
    for p in src.rglob("*"):
        if any(part in SKIP_COPY for part in p.parts) or p.name.endswith(".pyc") or p.name.endswith(".sqlite"):
            continue
        if p.is_dir():
            continue
        rel = p.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)


def build_dist(out_dir: Path):
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    # 1) static front-end + docs + config template
    for name in ("index.html", "app.js", "style.css", "README.md"):
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, out_dir / name)
    for name in (".gitignore", ".env.example"):
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, out_dir / name)

    # 2) tools (scripts + agent + launcher), skipping local binaries/data
    tools_dst = out_dir / "tools"
    _copy_tree(ROOT / "tools", tools_dst)
    for junk in tools_dst.rglob("__pycache__"):
        shutil.rmtree(junk, ignore_errors=True)

    # 3) demo data.js + placeholder asset built by the real build_site.py --sanitize
    tmp = Path(tempfile.mkdtemp(prefix="movielib_dist_"))
    data_dir = tmp / "data"
    site_dir = tmp / "site"
    env = dict(os.environ)
    env.update({
        "MOVIE_DATA_DIR": str(data_dir),
        "MOVIE_SITE_DIR": str(site_dir),
        "MOVIE_SANITIZE": "1",
        "MOVIE_NAS_HOST": "",
        "MOVIE_NAS_ROOT": "",
    })
    for k in ("TMDB_READ_TOKEN", "TMDB_API_KEY", "LLM_API_KEY"):
        env.pop(k, None)
    subprocess.run([sys.executable, str(HERE / "seed_demo.py"), "--data-dir", str(data_dir)],
                   check=True, env=env)
    subprocess.run([sys.executable, str(HERE / "build_site.py"), "--sanitize"],
                   check=True, env=env)
    shutil.copy2(site_dir / "data.js", out_dir / "data.js")
    asset_src = site_dir / "assets" / "placeholder.svg"
    if asset_src.exists():
        (out_dir / "assets").mkdir(exist_ok=True)
        shutil.copy2(asset_src, out_dir / "assets" / "placeholder.svg")
    shutil.rmtree(tmp, ignore_errors=True)
    return out_dir


def check_dist(out_dir: Path):
    hits = []
    rx = [re.compile(p, re.I) for p in FORBIDDEN]
    skip_rel = {"tools/scripts/sanitize_dist.py"}
    for p in out_dir.rglob("*"):
        if not p.is_file() or p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}:
            continue
        if str(p.relative_to(out_dir)).replace("\\", "/") in skip_rel:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat in rx:
            m = pat.search(text)
            if m:
                hits.append((str(p.relative_to(out_dir)), pat.pattern, m.group(0)[:60]))
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist"))
    args = ap.parse_args(argv)
    out = build_dist(Path(args.out))
    hits = check_dist(out)
    if hits:
        print("SELF-CHECK FAILED:")
        for f, pat, sample in hits:
            print(f"  {f}: /{pat}/ -> {sample!r}")
        return 1
    n_files = sum(1 for p in out.rglob("*") if p.is_file())
    size_mb = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / 1e6
    print(f"dist ready: {out} ({n_files} files, {size_mb:.1f} MB), self-check clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
