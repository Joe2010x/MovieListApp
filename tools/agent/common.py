"""Shared bootstrap: puts tools/scripts on sys.path and exposes config."""
import os
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import config as C  # noqa: E402
from parse_movie import clean_title, parse_movie_name  # noqa: E402,F401


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def rel_to_library(path: Path, library_root: Path):
    """Return posix path relative to library_root, or None when outside it."""
    try:
        return path.resolve().relative_to(library_root.resolve()).as_posix()
    except Exception:  # noqa: BLE001
        return None


def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)
    return p


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")
