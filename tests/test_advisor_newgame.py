"""跨局重置的判据与 `ui._update` 同源：GameState 换对象或 `_create_ts` 变化。

旧口径挂在 `_recorded` 上 —— 只有「看见了上一局的 game_over」才会重置。
日志半途接入时上一局的收尾永远看不到，上一局的回合记录就会串进下一局；
反过来，同一局因为日志重建而重放时又不能重记一遍。
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hsai import cards as cards_mod, state
from hsai.advisor import Advisor

FIXTURE = Path(__file__).parent / "fixtures" / "sample_game.log"
MULLIGAN_LINES = 40      # 留牌阶段为止的日志前缀，避免局末写盘副作用


class AdvisorNewGameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.text = "\n".join(
            FIXTURE.read_text(encoding="utf-8").splitlines()[:MULLIGAN_LINES])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # 不传 meta_path 会去读真实的 data/ 目录
        self.adv = Advisor(self.db, meta_path=Path(self._tmp.name) / "meta")

    def _game(self, ts: str) -> state.GameState:
        st = state.replay_log_text(self.text, self.db)
        st._create_ts = ts
        return st

    def test_previous_game_does_not_leak_without_game_over(self) -> None:
        """上一局没被看见收尾（半途接入），新局开局也要清干净。"""
        self.adv.snapshot(self._game("game-1"))
        self.adv._game_turns = [{"turn": 1}]
        self.adv._mulligan_shown = True
        self.adv._turn_rec = object()
        self.adv._last_advice = {"lines": []}
        self.adv.last_findings = ["上局复盘"]
        self.adv._issues = ["上局问题"]

        self.adv.snapshot(self._game("game-2"))

        # 留牌建议这一帧自己会重算并置 _mulligan_shown，所以那两项在这里看不出区别
        self.assertEqual(self.adv._game_turns, [])
        self.assertIsNone(self.adv._turn_rec)
        self.assertIsNone(self.adv._last_advice)
        self.assertNotIn("上局复盘", self.adv.last_findings)
        self.assertNotIn("上局问题", self.adv._issues)

    def test_same_game_object_is_not_reset(self) -> None:
        """同一局反复刷帧（每帧换不换对象都可能）：不能反复清空。"""
        st = self._game("game-1")
        self.adv.snapshot(st)
        self.adv._mulligan_shown = True
        self.adv._last_advice = {"lines": [{"title": "留牌"}]}
        self.adv._turn_rec = {"turn": 3}
        self.adv._game_turns = [{"turn": 3}]

        self.adv.snapshot(st)

        self.assertTrue(self.adv._mulligan_shown)
        self.assertEqual(self.adv._last_advice, {"lines": [{"title": "留牌"}]})
        self.assertEqual(self.adv._turn_rec, {"turn": 3})
        self.assertEqual(self.adv._game_turns, [{"turn": 3}])

    def test_replayed_same_game_is_not_recorded_twice(self) -> None:
        """同一局换对象但时间戳没变（日志重建/回放绕回）：不能擦掉复盘重记一遍。"""
        st = self._game("game-1")
        self.adv._deck_state = st
        self.adv._deck_game_ts = "game-1"
        self.adv._recorded = True
        self.adv._record_result = lambda *a, **k: None      # type: ignore[method-assign]
        self.adv._finish_game = lambda *a, **k: None        # type: ignore[method-assign]

        st2 = self._game("game-1")          # 新对象，同一局
        st2.phase = "game_over"
        st2.game_over = True
        st2.winner = 1
        snap = self.adv.snapshot(st2)

        self.assertTrue(self.adv._recorded)
        self.assertNotIn("our_turns", snap, "同一局不该再录一遍")


if __name__ == "__main__":
    unittest.main()
