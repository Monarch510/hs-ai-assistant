"""任务牌/奥秘 HAND→SECRET 要算「打出」，别在复盘里当成空过回合。"""

import unittest

from hsai import cards, state
from hsai.state_types import Entity, ZONE_HAND, ZONE_SECRET


class SecretZonePlayTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = cards.load()
        self.st = state.GameState(self.db)
        self.st.our_id = 1
        self.st.opp_id = 2
        self.st.turn = 2

    def _entity(self, eid: int, ctrl: int, card_id: str) -> Entity:
        e = Entity(id=eid, card_id=card_id, controller=ctrl, zone=ZONE_HAND)
        self.st.entities[eid] = e
        return e

    def test_our_quest_in_secret_zone(self) -> None:
        e = self._entity(50, self.st.our_id, "TLC_817")
        self.st._on_zone_change(e, ZONE_HAND, ZONE_SECRET)
        self.assertIn("打出 寻求平衡", self.st.turn_actions[self.st.turn])
        self.assertIn("TLC_817", self.st.our_played)

    def test_opponent_secret_is_fed(self) -> None:
        e = self._entity(51, self.st.opp_id, "CORE_EX1_130")
        self.st._on_zone_change(e, ZONE_HAND, ZONE_SECRET)
        self.assertTrue(any(f["card_id"] == "CORE_EX1_130" for f in self.st.feed))

    def test_enchantment_not_counted(self) -> None:
        e = self._entity(52, self.st.our_id, "BE_771e")
        self.st._on_zone_change(e, ZONE_HAND, ZONE_SECRET)
        self.assertNotIn(self.st.turn, self.st.turn_actions)


if __name__ == "__main__":
    unittest.main()
