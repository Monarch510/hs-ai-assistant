"""留牌建议只在兜底第一帧出现、下一帧消失的回归测试。

有些客户端在留牌阶段不给我方手牌的 cardId，等揭示出来已进入对局，
advisor 会在前两回合补一次留牌建议。补完那一刻 snap 里有 mulligan，
但下一帧生成分支不再进、snap 又没缓存，留牌窗就闪一下消失。
"""

from __future__ import annotations

import unittest
from pathlib import Path

from hsai import cards as cards_mod
from hsai.advisor import Advisor
from hsai.state import replay_log_text

FIXTURE = Path(__file__).parent / "fixtures" / "sample_game.log"


class MulliganAdvicePersistenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.text = FIXTURE.read_text(encoding="utf-8")

    def _playing_state(self, turn: int):
        st = replay_log_text(self.text, self.db)
        st.turn = turn
        return st

    def test_fallback_advice_persists_on_next_snapshot(self) -> None:
        st = self._playing_state(2)
        adv = Advisor(self.db)
        first = adv.snapshot(st)
        self.assertTrue((first.get("mulligan") or {}).get("advice"))
        second = adv.snapshot(st)
        self.assertTrue((second.get("mulligan") or {}).get("advice"),
                        "兜底补的留牌建议下一帧不该消失，否则留牌窗闪一下就没了")

    def test_fallback_advice_clears_after_early_turns(self) -> None:
        st = self._playing_state(2)
        adv = Advisor(self.db)
        adv.snapshot(st)
        st.turn = 5
        later = adv.snapshot(st)
        self.assertFalse((later.get("mulligan") or {}).get("advice"),
                         "过了起手回合仍挂着留牌建议会一直挡在选牌位")


if __name__ == "__main__":
    unittest.main()
