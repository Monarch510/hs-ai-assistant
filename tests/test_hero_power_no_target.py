"""无目标英雄技能（加甲/抽牌）也要记进回合动作。

Target=0 的英雄技能日志里没有 target_ref 实体引用，以前 tname 为空就整段跳过，
复盘里 T3/T5/T7/T9 的「全副武装！」全成了空过回合。
"""

from __future__ import annotations
import unittest

from hsai import cards, state
from hsai.state_types import Entity


class HeroPowerNoTargetTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = cards.load()
        self.st = state.GameState(self.db)
        self.st.our_id = 1
        self.st.turn = 3

    def test_no_target_hero_power_records_action(self) -> None:
        d = {"ref": {"card_id": "HERO_01dbp", "controller": 1}, "target_ref": {}}
        self.st._record_hero_power(d)
        self.assertIn("英雄技能 全副武装！", self.st.turn_actions[3])

    def test_duplicate_no_target_hero_power_counted_once(self) -> None:
        d = {"ref": {"card_id": "HERO_01dbp", "controller": 1}, "target_ref": {}}
        self.st._record_hero_power(d)
        self.st._record_hero_power(d)
        self.assertEqual(self.st.turn_actions[3], ["英雄技能 全副武装！"])

    def test_targeted_hero_power_unchanged(self) -> None:
        self.st.entities[50] = Entity(id=50, card_id="CS2_182", controller=2,
                                      zone=state.ZONE_PLAY, tags={"HEALTH": 5})
        d = {"ref": {"card_id": "HERO_01dbp", "controller": 1},
             "target_ref": {"id": 50, "card_id": "CS2_182"}}
        self.st._record_hero_power(d)
        self.assertEqual(len(self.st.turn_actions[3]), 1)
        self.assertTrue(self.st.turn_actions[3][0].startswith("英雄技能"))
        self.assertTrue(self.st.turn_hero_targets[3])
        self.assertEqual(self.st.turn_hero_targets[3][0]["target_name"], "冰风雪人")


if __name__ == "__main__":
    unittest.main()
