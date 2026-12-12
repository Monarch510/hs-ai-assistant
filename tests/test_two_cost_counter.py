"""局内实付 2 费计数：按日志 COST，不按卡面费用。"""

from __future__ import annotations

import unittest

from hsai import cards, powerlog, state
from hsai.advisor import Advisor
from hsai.state_types import Entity

DB = cards.load()


def play(eid: int, card_id: str, cost: int, st: state.GameState) -> None:
    """造一次我方出牌：实体带实付费，触发 ZONE→PLAY 计数。"""
    st.entities[eid] = Entity(id=eid, card_id=card_id, controller=st.our_id,
                              zone=state.ZONE_HAND, tags={"COST": cost})
    st.apply(powerlog.Event("tag_change",
                            {"tag": "ZONE", "entity": eid, "value": state.ZONE_PLAY}, ""))


class TwoCostCounterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.st = state.GameState(DB)
        self.st.our_id = 1

    def test_counts_actual_cost_two(self) -> None:
        play(50, "CORE_CS2_108", 2, self.st)   # 卡面 1 费、日志实付 2
        self.assertEqual(self.st.two_cost_played, 1)

    def test_counts_discounted_three_to_two(self) -> None:
        play(51, "AT_002", 2, self.st)          # 卡面 3 费、被减到 2
        self.assertEqual(self.st.two_cost_played, 1)

    def test_skips_original_two_discounted_to_one(self) -> None:
        play(52, "AT_003", 1, self.st)          # 卡面 2 费、实付 1
        self.assertEqual(self.st.two_cost_played, 0)

    def test_snapshot_and_reset(self) -> None:
        play(53, "CORE_CS2_108", 2, self.st)
        snap = Advisor(DB).snapshot(self.st)
        self.assertEqual(snap["two_cost_played"], self.st.two_cost_played)
        self.assertEqual(snap["two_cost_played"], 1)
        self.st.reset()
        self.assertEqual(self.st.two_cost_played, 0)
        self.assertEqual(Advisor(DB).snapshot(self.st)["two_cost_played"], 0)


if __name__ == "__main__":
    unittest.main()
