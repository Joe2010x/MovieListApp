"""Shared config for the MovieListApp pipeline.

Nothing sensitive lives in this file: credentials and machine-specific paths
come from environment variables or a local `.env` file (see `.env.example`).
Unset values fall back to repo-relative defaults so the pipeline runs from a
fresh checkout.
"""
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path):
    """Minimal .env loader (no third-party dependency). Existing env wins."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_load_dotenv(Path(os.environ.get("MOVIE_ENV_FILE", "")).expanduser()
             if os.environ.get("MOVIE_ENV_FILE") else ROOT / ".env")


def _path_env(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser() if value else default


def _list_env(name: str):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return []
    parts = [p.strip() for p in raw.replace(";", os.pathsep).split(os.pathsep)]
    return [Path(p).expanduser() for p in parts if p]


# Where the media roots are mounted on this machine (NAS share, external disk...).
NAS_HOST = os.environ.get("MOVIE_NAS_HOST", "").strip()
NAS_ROOT = _path_env("MOVIE_NAS_ROOT", Path(""))
NAS_APP_DIR = _path_env("MOVIE_APP_DIR", ROOT)
LIBRARY_ROOT = _path_env("MOVIE_LIBRARY_ROOT", NAS_ROOT if str(NAS_ROOT) not in ("", ".") else ROOT)

BUILD_DIR = _path_env("MOVIE_BUILD_DIR", ROOT)
DATA_DIR = _path_env("MOVIE_DATA_DIR", BUILD_DIR / "data")
SITE_DIR = _path_env("MOVIE_SITE_DIR", BUILD_DIR / "site")
DB_PATH = DATA_DIR / "library.sqlite"
POSTER_DIR = DATA_DIR / "posters"            # cached posters
BACKDROP_DIR = DATA_DIR / "backdrops"
TMDB_CACHE_DIR = DATA_DIR / "tmdb_cache"

SCAN_ROOTS = _list_env("MOVIE_SCAN_ROOTS")
INCOMING_DIRS = _list_env("MOVIE_INCOMING_DIR") or [ROOT / "incoming"]

# Optional binaries. Empty string means "not installed" and features that need
# them degrade gracefully instead of crashing.
FFPROBE_BIN = os.environ.get("FFPROBE_BIN", "").strip() or (shutil.which("ffprobe") or "")
FFMPEG_BIN = os.environ.get("FFMPEG_BIN", "").strip() or (shutil.which("ffmpeg") or "")
YTDLP_BIN = os.environ.get("YTDLP_BIN", "").strip() or (shutil.which("yt-dlp") or "")

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".ts", ".m2ts", ".rmvb", ".rm",
              ".mpg", ".mpeg", ".m4v", ".webm", ".iso", ".vob", ".3gp", ".f4v", ".mts", ".divx"}
SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".vtt", ".sub"}
SKIP_DIR_NAMES = {"$RECYCLE.BIN", "System Volume Information", "@eaDir", "#recycle", ".AppleDouble",
                  ".Trashes", ".Spotlight-V100", ".fseventsd"}

# Section -> folder name under the library root.
SECTION_ROOTS = {
    "movie": "电影",
    "tv": "剧集",
}
UNKNOWN_FOLDER = "未分类"

TMDB_IMG = os.environ.get("TMDB_IMAGE_BASE", "https://image.tmdb.org/t/p")


def load_tmdb_creds():
    """Return (read_access_token, api_key). Only environment variables are read."""
    tok = os.environ.get("TMDB_READ_TOKEN", "").strip()
    key = os.environ.get("TMDB_API_KEY", "").strip()
    return tok, key


TMDB_READ_TOKEN, TMDB_API_KEY = load_tmdb_creds()


def ffprobe_path() -> str:
    """Re-read the ffprobe location at call time (handy for tests)."""
    return os.environ.get("FFPROBE_BIN", "").strip() or shutil.which("ffprobe") or FFPROBE_BIN
