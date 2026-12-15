"""Unit tests for the movie agent (synthetic names/files only)."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from agent import classify, dedupe, enrich, organize, watcher  # noqa: E402
from agent.common import C  # noqa: E402
from agent.db import connect, init  # noqa: E402


class _TempEnv(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agent_test_"))
        self._old = {k: getattr(C, k) for k in ("DATA_DIR", "SITE_DIR", "ROOT", "NAS_ROOT", "LIBRARY_ROOT")}
        (self.tmp / "data").mkdir()
        C.DATA_DIR = self.tmp / "data"
        C.SITE_DIR = self.tmp / "site"
        C.ROOT = self.tmp
        C.NAS_ROOT = Path("")
        C.LIBRARY_ROOT = self.tmp / "library"
        self._env_backup = {k: os.environ.pop(k, None) for k in
                            ("TMDB_READ_TOKEN", "TMDB_API_KEY", "LLM_API_KEY", "OPENSUB_API_KEY",
                             "MOVIE_LEGACY_DB")}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k, v in self._old.items():
            setattr(C, k, v)
        for k, v in self._env_backup.items():
            if v is not None:
                os.environ[k] = v


class ClassifyTests(unittest.TestCase):
    def test_movie_name(self):
        info = classify.classify_file("星际穿越 (2014) 1080p.mkv", ["星际穿越"])
        self.assertEqual(info["section"], "movie")
        self.assertEqual(info["title"], "星际穿越")
        self.assertEqual(info["year"], 2014)

    def test_tv_episode(self):
        info = classify.classify_file("Some.Show.S01E02.1080p.mkv", ["Some Show"])
        self.assertEqual(info["section"], "tv")
        self.assertEqual(info["season"], 1)
        self.assertIn("Some", info["show"])

    def test_tv_season_dir(self):
        info = classify.classify_file("第01集.mp4", ["示例剧集", "Season 02"])
        self.assertEqual(info["section"], "tv")
        self.assertEqual(info["season"], 2)
        self.assertTrue(info["show"])

    def test_dest_rel_movie(self):
        rel = classify.dest_rel({"section": "movie", "title": "Demo Film"}, "Demo Film (2020).mp4")
        self.assertEqual(rel, "电影/Demo Film/Demo Film (2020).mp4")

    def test_dest_rel_tv(self):
        rel = classify.dest_rel({"section": "tv", "show": "Demo Show", "season": 3}, "e01.mkv")
        self.assertEqual(rel, "剧集/Demo Show/Season 03/e01.mkv")

    def test_sanitize_name(self):
        self.assertNotIn("/", classify.sanitize_name("a/b:c"))


class FingerprintTests(_TempEnv):
    def test_same_and_diff(self):
        a = self.tmp / "a.bin"
        b = self.tmp / "b.bin"
        c = self.tmp / "c.bin"
        a.write_bytes(b"x" * 4096)
        b.write_bytes(b"x" * 4096)
        c.write_bytes(b"y" * 4096)
        self.assertEqual(dedupe.fingerprint(a), dedupe.fingerprint(b))
        self.assertNotEqual(dedupe.fingerprint(a), dedupe.fingerprint(c))

    def test_dedupe_paths(self):
        a = self.tmp / "a.bin"
        b = self.tmp / "b.bin"
        a.write_bytes(b"z" * 2048)
        b.write_bytes(b"z" * 2048)
        uniq, dupes = dedupe.dedupe_paths([a, b])
        self.assertEqual(len(uniq), 1)
        self.assertEqual(len(dupes), 1)


class WatcherTests(unittest.TestCase):
    def test_update_state_real_file(self):
        tmp = Path(tempfile.mkdtemp(prefix="watch_test_"))
        try:
            f = tmp / "movie.mp4"
            f.write_bytes(b"0" * 100)
            state, ready = watcher.update_state({}, [f], now=10)
            self.assertEqual(ready, [])
            self.assertEqual(state[str(f)]["stable"], 1)
            state, ready = watcher.update_state(state, [f], now=11)
            self.assertEqual(ready, [f])
            f.write_bytes(b"0" * 200)
            state, ready = watcher.update_state(state, [f], now=12)
            self.assertEqual(ready, [])
            self.assertEqual(state[str(f)]["stable"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_temp_names_filtered(self):
        tmp = Path(tempfile.mkdtemp(prefix="watch_test_"))
        try:
            (tmp / "a.mp4").write_bytes(b"0" * 64)
            (tmp / "b.mp4.part").write_bytes(b"0" * 64)
            (tmp / "c.mp4.aria2").write_bytes(b"0" * 64)
            names = [p.name for p in watcher.list_candidates([tmp], min_size=1)]
            self.assertEqual(names, ["a.mp4"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

class OrganizeTests(_TempEnv):
    def test_transfer_dry_run_and_apply_and_rollback(self):
        lib = self.tmp / "library"
        lib.mkdir()
        src = self.tmp / "in.mkv"
        src.write_bytes(b"v" * 128)
        dest = lib / "电影" / "X" / "in.mkv"
        dry = organize.apply_transfer(src, dest, lib, mode="move", dry_run=True)
        self.assertTrue(dry["ok"] and dry["dry_run"])
        self.assertFalse(dest.exists())
        real = organize.apply_transfer(src, dest, lib, mode="move", dry_run=False)
        self.assertTrue(real["ok"])
        self.assertTrue(dest.exists())
        self.assertFalse(src.exists())
        report = organize.rollback([real])
        self.assertEqual(report[0]["status"], "restored")
        self.assertTrue(src.exists())

    def test_guard_outside_root(self):
        lib = self.tmp / "library"
        lib.mkdir()
        src = self.tmp / "in2.mkv"
        src.write_bytes(b"v" * 16)
        out = organize.apply_transfer(src, self.tmp / "elsewhere" / "in2.mkv", lib, dry_run=True)
        self.assertFalse(out["ok"])
        self.assertIn("outside", out["error"])

    def test_import_files_apply(self):
        db = connect(self.tmp / "data" / "library.sqlite")
        init(db)
        lib = self.tmp / "library"
        watch = self.tmp / "incoming"
        lib.mkdir()
        watch.mkdir()
        f = watch / "zzz mystery film 12345 (2021) 1080p.mkv"
        f.write_bytes(b"data" * 64)
        opts = enrich.opts_with(assets=False, probe=False, llm=False)
        transfers, skipped, review = organize.import_files(
            db, [f], lib, apply=True, mode="move", opts=opts, watch_root=watch)
        self.assertEqual(len(transfers), 1)
        self.assertTrue(transfers[0]["ok"])
        self.assertTrue(Path(transfers[0]["dst"]).exists())
        row = db.execute("SELECT * FROM items WHERE rel_path=?", (transfers[0]["rel_path"],)).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["section"], "movie")
        self.assertTrue(transfers[0].get("fingerprint"))
        db.close()


class MetadataScoreTests(unittest.TestCase):
    def test_pick_best(self):
        from agent import metadata
        results = [
            {"title": "Other Film", "original_title": "Other Film", "release_date": "2020-01-01",
             "vote_count": 100},
            {"title": "Demo Film", "original_title": "Demo Film", "release_date": "2019-05-01",
             "vote_count": 500},
        ]
        best, score = metadata.pick_best(results, "Demo Film", 2019)
        self.assertIsNotNone(best)
        self.assertEqual(best["title"], "Demo Film")
        self.assertGreaterEqual(score, 0.65)
        best2, _ = metadata.pick_best(results, "Completely Unknown", 1990)
        self.assertIsNone(best2)

    def test_extract_details(self):
        from agent import metadata
        det = {
            "id": 42, "title": "示例", "original_title": "Demo", "release_date": "2020-02-02",
            "vote_average": 7.24, "vote_count": 10, "runtime": 99,
            "genres": [{"name": "剧情"}], "original_language": "zh",
            "production_countries": [{"name": "China"}], "overview": "o",
            "credits": {"crew": [{"job": "Director", "name": "D"}],
                        "cast": [{"name": "A", "character": "B"}]},
            "videos": {"results": [{"site": "YouTube", "type": "Trailer", "key": "abc"}]},
            "poster_path": "/p.jpg", "backdrop_path": "/b.jpg",
        }
        out = metadata.extract_details(det)
        self.assertEqual(out["year"], 2020)
        self.assertEqual(out["director"], "D")
        self.assertEqual(out["trailer_url"], "https://www.youtube.com/watch?v=abc")
        self.assertEqual(out["cast_json"], [["A", "B"]])


if __name__ == "__main__":
    unittest.main()

