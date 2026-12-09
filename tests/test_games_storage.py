"""一局一个文件：写完能读、按时间排、坏文件不拖垮整批。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai import review
from hsai.paths import GAMES_DIR


class GamesStorageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.games_dir = Path(self.tmp.name) / "games"
        patcher = mock.patch.object(review, "GAMES_DIR", self.games_dir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write(self, ts: str, result: str = "win") -> None:
        review.append_game(review.GameRecord(ts=ts, result=result,
                                             our_class="MAGE", opp_class="PRIEST",
                                             mulligan={"hand": [], "kept": []}))

    def test_two_records_become_two_sorted_files(self) -> None:
        self._write("2026-12-08T21:00:00", "win")
        self._write("2026-12-08T22:00:00", "loss")
        files = sorted(self.games_dir.glob("*.json"))
        self.assertEqual([f.name for f in files],
                         ["2026-12-08T21-00-00.json", "2026-12-08T22-00-00.json"])
        for f in files:
            self.assertIsInstance(json.loads(f.read_text(encoding="utf-8")), dict)
        games = review.load_games()
        self.assertEqual([g["ts"] for g in games],
                         ["2026-12-08T21:00:00", "2026-12-08T22:00:00"])
        self.assertEqual([g["result"] for g in games], ["win", "loss"])

    def test_file_name_has_no_colon(self) -> None:
        self._write("2026-12-08T21:00:00")
        name = next(self.games_dir.glob("*.json")).name
        self.assertNotIn(":", name)

    def test_broken_file_is_skipped(self) -> None:
        self._write("2026-12-08T21:00:00", "win")
        (self.games_dir / "2026-12-08T21-30-00.json").write_text('{"ts": "half', encoding="utf-8")
        self._write("2026-12-08T22:00:00", "loss")
        games = review.load_games()
        self.assertEqual([g["ts"] for g in games],
                         ["2026-12-08T21:00:00", "2026-12-08T22:00:00"])

    def test_work_order_points_to_game_file(self) -> None:
        out = review.render_work_order({"ts": "2026-12-08T21:00:00", "turn_details": []})
        self.assertIn("明细：data/games/2026-12-08T21-00-00.json", out)


if __name__ == "__main__":
    unittest.main()
