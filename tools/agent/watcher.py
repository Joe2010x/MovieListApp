"""Watch-folder helpers: detect finished downloads and stable files."""
import os
import time
from pathlib import Path

from .common import C
from .db import get_kv, set_kv

TEMP_EXTS = {".part", ".partial", ".!qb", ".aria2", ".crdownload", ".tmp", ".download", ".td", ".bc!"}
MIN_SIZE = 20 * 1024 * 1024
STATE_KEY = "agent_watch_state"


def _is_temp_name(name: str) -> bool:
    low = name.lower()
    if name.startswith(".") or name.startswith("._"):
        return True
    return any(low.endswith(ext) for ext in TEMP_EXTS)


def list_candidates(watch_dirs, min_size=MIN_SIZE):
    """All plausible video files inside watch dirs (not yet filtered for stability)."""
    out = []
    for d in watch_dirs:
        root = Path(d).expanduser()
        if not root.exists():
            continue
        for dp, dn, fns in os.walk(root):
            dn[:] = [x for x in dn if x not in C.SKIP_DIR_NAMES and not x.startswith(".")]
            for fn in fns:
                if _is_temp_name(fn):
                    continue
                if os.path.splitext(fn)[1].lower() not in C.VIDEO_EXTS:
                    continue
                full = Path(dp) / fn
                try:
                    st = full.stat()
                except OSError:
                    continue
                if st.st_size < min_size:
                    continue
                out.append(full)
    return sorted(out)


def update_state(state: dict, files, now=None, once=False, settle=10, min_stable=2):
    """Update persistent stability state. Returns (new_state, ready_paths)."""
    now = time.time() if now is None else now
    new_state, ready = {}, []
    for p in files:
        key = str(p)
        try:
            st = Path(p).stat()
        except OSError:
            continue
        cur = {"size": st.st_size, "mtime": int(st.st_mtime), "stable": 1, "seen": now}
        prev = (state or {}).get(key)
        if prev and prev.get("size") == cur["size"] and prev.get("mtime") == cur["mtime"]:
            cur["stable"] = int(prev.get("stable", 0)) + 1
            cur["seen"] = prev.get("seen", now)
        elif prev:
            cur["stable"] = 1
        new_state[key] = cur
        if cur["stable"] >= min_stable:
            ready.append(Path(p))
        elif once and (now - st.st_mtime) >= settle:
            ready.append(Path(p))
    return new_state, ready


def poll_once(db, watch_dirs, once=False, min_size=MIN_SIZE, settle=10, min_stable=2):
    """List candidates, update state in kv, return ready files."""
    files = list_candidates(watch_dirs, min_size=min_size)
    state = get_kv(db, STATE_KEY, {}) or {}
    new_state, ready = update_state(state, files, once=once, settle=settle, min_stable=min_stable)
    # drop entries that disappeared
    new_state = {k: v for k, v in new_state.items() if Path(k).exists()}
    set_kv(db, STATE_KEY, new_state)
    db.commit()
    return ready
