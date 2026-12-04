"""对面投降结束的一局：胜负与「漏斩」复盘都要按真实结果来。

两条独立根因：
· PLAYSTATE 用玩家名引用（Entity=对手名），以前只看 e.controller；本局日志把
  两个玩家都绑到了同一个实体上，controller 是我方，于是「对面认输/LOST」
  被算成我方输。
· summarize() 不管输赢，只要最后一回合标了 lethal_available 就报「有斩杀没斩」；
  对面都投降了，这一回合斩不斩都赢了，不该再念叨。
"""

from __future__ import annotations

import unittest

from hsai import powerlog as pl
from hsai import review
from hsai.state import GameState


class ConcedeWinnerTest(unittest.TestCase):
    def _state(self) -> GameState:
        st = GameState()
        st.game_started = True
        st.our_id = 1
        # 这局日志的真实形态：两个 pid 都指到同一个实体（它的 controller=1）
        st.player_ids = {1: 17, 2: 17}
        st._entity(17).controller = 1
        st._name_player = {"me#5142": 1, "opp#51974": 2}
        return st

    def _playstate(self, st: GameState, name: str, value: int) -> None:
        st.apply(pl.Event("tag_change",
                          {"entity": None, "ref": {"name": name},
                           "tag": "PLAYSTATE", "value": value}, ""))

    def test_opponent_concede_means_we_won(self) -> None:
        st = self._state()
        self._playstate(st, "opp#51974", 7)  # CONCEDED
        self.assertTrue(st.game_over)
        self.assertEqual(st.winner, 1)

    def test_won_and_lost_refs_stay_on_our_side(self) -> None:
        st = self._state()
        self._playstate(st, "opp#51974", 7)  # CONCEDED
        self._playstate(st, "me#5142", 4)    # WON
        self.assertEqual(st.winner, 1)
        self._playstate(st, "opp#51974", 3)  # LOST (PowerTaskList 重复管线)
        self.assertEqual(st.winner, 1)


class ConcedeMissedLethalTest(unittest.TestCase):
    def _findings(self, result: str, turns: list[dict]) -> list[str]:
        return review.summarize({"result": result, "turns": turns})

    def test_won_final_turn_is_not_missed_lethal(self) -> None:
        turns = [{"turn": 24, "lethal_available": True, "lethal_damage": 41, "killed": False}]
        findings = self._findings("win", turns)
        self.assertFalse(any("有斩杀没斩" in f for f in findings), findings)

    def test_earlier_turn_on_a_win_is_still_reported(self) -> None:
        turns = [{"turn": 10, "lethal_available": True, "lethal_damage": 20, "killed": False},
                 {"turn": 24, "lethal_available": True, "lethal_damage": 41, "killed": False}]
        findings = self._findings("win", turns)
        self.assertTrue(any("第 10 回合" in f for f in findings), findings)
        self.assertFalse(any("第 24 回合" in f for f in findings), findings)

    def test_lost_final_turn_is_still_missed_lethal(self) -> None:
        turns = [{"turn": 24, "lethal_available": True, "lethal_damage": 41, "killed": False}]
        findings = self._findings("loss", turns)
        self.assertTrue(any("有斩杀没斩" in f for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
